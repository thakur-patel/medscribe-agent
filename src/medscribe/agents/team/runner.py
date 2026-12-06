"""Run one case through agent_single or agent_team and return an eval record.

The record has the same keys as the other pipelines (so the eval summary code works) plus an
`agent` block with calls, ended-by reasons, denied calls, replans and the trajectory.
"""

from __future__ import annotations

import statistics
import time
import uuid
from collections import Counter
from typing import Any

from eval.cases import Case
from eval.checkers import score_case
from medscribe.agents.team.config import TeamConfig
from medscribe.agents.team.graph import TeamServices, create_team_graph, initial_state
from medscribe.agents.team.merge import merge_to_c1
from medscribe.agents.team.single import run_single
from medscribe.schemas import Prescription


def _record(
    case: Case,
    pipeline: str,
    c1_summary: dict[str, Any],
    prescription: Prescription | None,
    raw: Prescription | None,
    usage: dict[str, Any],
    latency_s: float,
    agent: dict[str, Any],
    errors: list[str],
) -> dict[str, Any]:
    metrics = score_case(case.expected, prescription, raw, case.transcript)
    ok = bool(c1_summary.get("ok")) and not errors
    return {
        "case_id": case.case_id,
        "tags": case.tags,
        **c1_summary,
        "ok": ok,
        "errors": errors or list(c1_summary.get("errors", [])),
        "pipeline": pipeline,
        "attempts": 1,
        "cost_usd": usage.get("cost_usd", 0.0),
        "latency_s": latency_s,
        "input_tokens": usage.get("input_tokens", 0),
        "output_tokens": usage.get("output_tokens", 0),
        "metrics": metrics.to_dict(),
        "prescription": prescription.model_dump() if prescription else None,
        "raw_prescription": raw.model_dump() if raw else None,
        "agent": agent,
    }


def _fatal_errors(runs: list[dict[str, Any]]) -> list[str]:
    errors = []
    for run in runs:
        if run["ended_by"] in {"llm_error", "parse_error"}:
            errors.append(f"{run['agent']}: {run['ended_by']} {'; '.join(run['errors'])[:160]}")
    return errors


def run_single_case(
    case: Case,
    llm: Any,
    prompt: str,
    cfg: TeamConfig,
    *,
    formulary: Any | None = None,
    sink: Any | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    res = run_single(
        case.transcript,
        llm,
        prompt,
        cfg.budget,
        formulary=formulary,
        max_steps=cfg.single.max_steps,
        sink=sink,
    )
    result, _ = merge_to_c1(res.draft, case.transcript)
    usage = res.meter.to_dict()
    out = res.outcome
    agent = {
        "kind": "single",
        "llm_calls": usage["llm_calls"],
        "tool_calls": usage["tool_calls"],
        "accepted": out.accepted,
        "rejected": out.rejected,
        "denied_calls": out.denied_calls,
        "duplicate_calls": out.duplicate_calls,
        "ended": {"single_agent": out.ended_by},
        "budget_exhausted": res.meter.exhausted_reason is not None,
        "exhausted_reason": res.meter.exhausted_reason,
        "denied_in_gate": sum(1 for e in res.tool_events if e["outcome"].startswith("denied")),
        "replans": [],
        "trajectory": {"steps": out.events, "tool_log": res.tool_log},
    }
    return _record(
        case,
        "agent_single",
        result.summary(),
        result.prescription,
        result.raw_prescription,
        usage,
        time.perf_counter() - started,
        agent,
        _fatal_errors([out.to_dict()]),
    )


def run_team_case(case: Case, graph: Any, *, patient_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    request_id = f"{case.case_id}-{uuid.uuid4().hex[:8]}"
    state_in = initial_state(
        request_id, case.transcript, patient_id=patient_id, approval_required=False
    )
    config = {"configurable": {"thread_id": request_id}}
    try:
        state = graph.invoke(state_in, config)
    except Exception as exc:  # a crashed graph is a failed run, scored as empty
        empty = Prescription()
        return _record(
            case,
            "agent_team",
            {"ok": False, "drops": []},
            empty,
            empty,
            {},
            time.perf_counter() - started,
            {"kind": "team", "crashed": f"{type(exc).__name__}: {exc}"[:200], "replans": []},
            [f"graph crashed: {type(exc).__name__}: {exc}"[:200]],
        )
    runs = state.get("agent_runs", [])
    usage = state.get("usage", {})
    events = state.get("tool_events", [])
    agent = {
        "kind": "team",
        "llm_calls": usage.get("llm_calls", 0),
        "tool_calls": usage.get("tool_calls", 0),
        "accepted": sum(r["accepted"] for r in runs),
        "rejected": sum(r["rejected"] for r in runs),
        "denied_calls": sum(r["denied_calls"] for r in runs),
        "duplicate_calls": sum(r["duplicate_calls"] for r in runs),
        "ended": {f"{r['agent']}#{i}": r["ended_by"] for i, r in enumerate(runs)},
        "budget_exhausted": usage.get("exhausted_reason") is not None
        or any(r["ended_by"].startswith("budget:") for r in runs),
        "exhausted_reason": usage.get("exhausted_reason"),
        "denied_in_gate": sum(1 for e in events if e["outcome"].startswith("denied")),
        "plan_source": (state.get("initial_plan") or {}).get("source"),
        "replans": [
            {"trigger": e["trigger"], "acted": e["acted"], "note": e["note"]}
            for e in state.get("replans", [])
        ],
        "handoff_status": [h["status"] for h in state.get("handoffs", [])],
        "trajectory": {
            "initial_plan": state.get("initial_plan"),
            "final_plan": state.get("plan"),
            "replans": state.get("replans", []),
            "handoffs": state.get("handoffs", []),
            "agent_runs": runs,
            "tool_log": state.get("tool_log", []),
            "node_summaries": state.get("node_summaries", []),
            "conflicts": state.get("conflicts", []),
        },
    }
    c1 = state.get("c1_result") or {"ok": False, "drops": []}
    prescription = (
        Prescription.model_validate(state["prescription"]) if state.get("prescription") else None
    )
    raw = (
        Prescription.model_validate(state["raw_prescription"])
        if state.get("raw_prescription")
        else None
    )
    return _record(
        case,
        "agent_team",
        c1,
        prescription,
        raw,
        usage,
        time.perf_counter() - started,
        agent,
        _fatal_errors(runs),
    )


def build_team_graph_for_eval(services: TeamServices, *, enable_replan: bool | None = None):
    from langgraph.checkpoint.memory import MemorySaver

    return create_team_graph(services, MemorySaver(), enable_replan=enable_replan)


def agent_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Trajectory and cost-of-agency numbers over a list of case records (all repeats)."""
    blocks = [r["agent"] for r in records if r.get("agent")]
    n = len(blocks)
    if n == 0:
        return {}
    ended = Counter()
    for b in blocks:
        for reason in (b.get("ended") or {}).values():
            ended[reason.split(":")[0] if reason.startswith("budget") else reason] += 1
    replan_triggers = Counter()
    replan_acted = 0
    for b in blocks:
        for e in b.get("replans", []):
            replan_triggers[e["trigger"]] += 1
            replan_acted += bool(e["acted"])
    llm = [b.get("llm_calls", 0) for b in blocks]
    tools = [b.get("tool_calls", 0) for b in blocks]
    return {
        "runs": n,
        "llm_calls_per_case_mean": round(statistics.fmean(llm), 3),
        "llm_calls_per_case_max": max(llm),
        "tool_calls_per_case_mean": round(statistics.fmean(tools), 3),
        "tool_calls_per_case_max": max(tools),
        "proposals_accepted_per_case_mean": round(
            statistics.fmean(b.get("accepted", 0) for b in blocks), 3
        ),
        "proposals_rejected_per_case_mean": round(
            statistics.fmean(b.get("rejected", 0) for b in blocks), 3
        ),
        "runs_with_rejected_proposal": sum(b.get("rejected", 0) > 0 for b in blocks),
        "denied_calls_total": sum(b.get("denied_calls", 0) for b in blocks),
        "duplicate_calls_total": sum(b.get("duplicate_calls", 0) for b in blocks),
        "runs_with_duplicate_call": sum(b.get("duplicate_calls", 0) > 0 for b in blocks),
        "budget_exhausted_runs": sum(bool(b.get("budget_exhausted")) for b in blocks),
        "agent_ended_by": dict(ended),
        "crashed_runs": sum(bool(b.get("crashed")) for b in blocks),
        "plans_from_default": sum(b.get("plan_source") == "default" for b in blocks),
        "replan_triggers": dict(replan_triggers),
        "replan_triggers_acted": replan_acted,
        "runs_with_replan": sum(any(e["acted"] for e in b.get("replans", [])) for b in blocks),
    }
