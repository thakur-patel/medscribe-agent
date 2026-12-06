"""The agent team as a LangGraph graph.

    plan -> intake_specialist -> medication_specialist -> diagnosis_advice_specialist
         -> supervisor_review -> (replan_step) -> merge
         -> get_patient_history -> find_medications -> validate_rules
         -> assemble_review_package -> team_report -> doctor_approval_gate

The downstream steps (patient history, formulary candidates, rules, review package and the
doctor approval gate) are the C2 graph's own nodes, taken from a C2 graph built with the same
services. The team does not copy them, and it does not change `agents/graph.py`. So the gate
that runs here is the exact function that runs in C2: it checks the content hash and waits for a
doctor. No agent in this graph can approve a draft.
"""

from __future__ import annotations

import copy
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, NotRequired

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from medscribe.agents.graph import C2Services, create_c2_graph
from medscribe.agents.history_agent import PatientHistoryAgent
from medscribe.agents.medication_agent import MedicationCandidateAgent
from medscribe.agents.prescription_agent import PrescriptionAssemblyAgent
from medscribe.agents.rules_agent import DeterministicRulesAgent
from medscribe.agents.state import C2State
from medscribe.agents.team.budget import BudgetMeter, estimate_tokens
from medscribe.agents.team.config import TeamConfig
from medscribe.agents.team.llm_step import complete_structured, parse_model
from medscribe.agents.team.merge import merge_to_c1, proposals_by_section
from medscribe.agents.team.messages import (
    HandOff,
    Plan,
    PlanOut,
    ProposedFieldSummary,
    default_plan,
)
from medscribe.agents.team.react import ReactOutcome, render_prompt, run_react
from medscribe.agents.team.roles import DIAGNOSIS, INTAKE, MEDICATION, SECTIONS, SUPERVISOR
from medscribe.agents.team.single import make_gate
from medscribe.agents.team.supervisor import (
    decide_replan,
    make_replan_events,
    normalise_plan,
    plan_text_for,
)
from medscribe.agents.team.tools import ToolBox
from medscribe.schemas import Transcript

PROMPT_KEYS = {
    SUPERVISOR: "team_plan",
    INTAKE: "team_intake",
    MEDICATION: "team_medication",
    DIAGNOSIS: "team_diagnosis_advice",
}


class TeamState(C2State):
    plan: NotRequired[dict]
    initial_plan: NotRequired[dict]
    draft: NotRequired[dict]
    usage: NotRequired[dict]
    handoffs: NotRequired[list[dict]]
    replans: NotRequired[list[dict]]
    replan_pending: NotRequired[dict | None]
    conflicts: NotRequired[list[dict]]
    agent_runs: NotRequired[list[dict]]
    tool_events: NotRequired[list[dict]]
    tool_log: NotRequired[list[dict]]
    lookups: NotRequired[list[dict]]
    patient_lookups: NotRequired[list[dict]]
    node_summaries: NotRequired[list[dict]]
    plan_report: NotRequired[dict]
    team_report: NotRequired[dict]


@dataclass(frozen=True)
class TeamServices:
    llm: Any
    prompts: dict[str, str]  # keys: team_plan, team_intake, team_medication, team_diagnosis_advice
    config: TeamConfig
    medication_agent: MedicationCandidateAgent
    rules_agent: DeterministicRulesAgent = field(default_factory=DeterministicRulesAgent)
    prescription_agent: PrescriptionAssemblyAgent = field(default_factory=PrescriptionAssemblyAgent)
    patient_history_agent: PatientHistoryAgent | None = None
    formulary: Any | None = None  # what the agents' lookup_formulary tool searches
    patient_source: Callable[[str], dict | None] | None = None
    sink: Any | None = None  # an observability TraceWriter, optional


def _downstream_nodes(services: TeamServices) -> dict[str, Any]:
    """Take the C2 graph's own downstream nodes (including the approval gate) as they are."""
    c2 = C2Services(
        c1=None,  # type: ignore[arg-type]  # the extract node is never taken from here
        medication_agent=services.medication_agent,
        rules_agent=services.rules_agent,
        prescription_agent=services.prescription_agent,
        patient_history_agent=services.patient_history_agent,
    )
    graph = create_c2_graph(c2, MemorySaver())
    names = (
        "get_patient_history",
        "find_medications",
        "validate_rules",
        "assemble_review_package",
        "doctor_approval_gate",
    )
    return {name: graph.nodes[name].bound for name in names}


def _summaries(state: TeamState, node: str, text: str) -> list[dict]:
    return [*state.get("node_summaries", []), {"node": node, "summary": text}]


def _meter(services: TeamServices, state: TeamState) -> BudgetMeter:
    return BudgetMeter(services.config.budget, state.get("usage"))


def _record_run(state: TeamState, outcome: ReactOutcome, box: ToolBox) -> dict[str, list]:
    return {
        "agent_runs": [*state.get("agent_runs", []), outcome.to_dict()],
        "tool_events": [*state.get("tool_events", []), *box.gate.events],
        "tool_log": [*state.get("tool_log", []), *box.log],
        "lookups": [*state.get("lookups", []), *box.lookups],
        "patient_lookups": [*state.get("patient_lookups", []), *box.patient_lookups],
    }


def _status_of(outcome: ReactOutcome) -> str:
    if outcome.ended_by == "finish":
        return "complete"
    if outcome.ended_by.startswith("budget:"):
        return "budget_exhausted"
    if outcome.ended_by == "llm_error":
        return "failed"
    return "partial"


def _handoff(owner: str, step_id: str, outcome: ReactOutcome, draft: dict) -> HandOff:
    rows = proposals_by_section(draft, SECTIONS[owner])
    return HandOff(
        from_agent=owner,
        step_id=step_id,
        sections=list(SECTIONS[owner]),
        fields=[ProposedFieldSummary(**r) for r in rows],
        open_questions=outcome.open_questions,
        status=_status_of(outcome),  # type: ignore[arg-type]
        llm_calls=outcome.llm_calls,
        tool_calls=outcome.tool_calls,
        rejected=outcome.rejected,
        ended_by=outcome.ended_by,
    )


def create_team_graph(
    services: TeamServices, checkpointer: Any, *, enable_replan: bool | None = None
):
    """Build the team graph. `enable_replan=None` follows the config."""
    if checkpointer is None:
        raise ValueError("the team graph requires an explicit checkpointer")
    config = services.config
    replan_on = config.features.replan if enable_replan is None else enable_replan
    downstream = _downstream_nodes(services)
    shares = config.shares.model_dump()

    def plan_node(state: TeamState) -> dict:
        transcript = Transcript.model_validate(state["transcript"])
        meter = _meter(services, state)
        prompt = render_prompt(
            services.prompts["team_plan"],
            agent=SUPERVISOR,
            transcript_text=transcript.to_prompt_text(),
            task="",
        )
        plan = default_plan()
        note = "default plan (no model call)"
        messages = [{"role": "user", "content": prompt}]
        reason = meter.check_llm(estimate_tokens(messages))
        if reason is None:
            try:
                started = time.perf_counter()
                response = complete_structured(services.llm, messages, "team_plan", PlanOut)
                meter.charge_llm(response.input_tokens, response.output_tokens, response.cost_usd)
                plan = normalise_plan(parse_model(response.text, PlanOut))
                n_med = len(plan.expected_medicines)
                note = f"model plan: {len(plan.steps)} steps, {n_med} expected medicine(s)"
                if services.sink is not None:
                    services.sink.record(
                        "agent.plan",
                        agent=SUPERVISOR,
                        input_tokens=response.input_tokens,
                        output_tokens=response.output_tokens,
                        cost_usd=response.cost_usd,
                        latency_s=time.perf_counter() - started,
                    )
            except Exception as exc:  # a failed plan call falls back to the fixed plan
                plan = default_plan([f"plan call failed: {type(exc).__name__}: {exc}"[:200]])
                note = "default plan (plan call failed)"
        else:
            plan = default_plan([f"plan call skipped: budget {reason}"])
        return {
            "plan": plan.model_dump(),
            "initial_plan": plan.model_dump(),
            "draft": {},
            "usage": meter.to_dict(),
            "handoffs": [],
            "replans": [],
            "replan_pending": None,
            "conflicts": [],
            "node_summaries": _summaries(state, "plan", note),
        }

    def run_specialist(
        state: TeamState, owner: str, step_id: str, goal: str, plan_text: str, max_steps: int
    ) -> tuple[dict, ReactOutcome, HandOff, ToolBox]:
        transcript = Transcript.model_validate(state["transcript"])
        meter = _meter(services, state)
        draft = copy.deepcopy(state.get("draft", {}))
        box = ToolBox(
            transcript=transcript,
            draft=draft,
            gate=make_gate(services.sink),
            meter=meter,
            formulary=services.formulary,
            patient_source=services.patient_source,
            patient_id=state.get("patient_id"),
        )
        prompt = render_prompt(
            services.prompts[PROMPT_KEYS[owner]],
            agent=owner,
            transcript_text=transcript.to_prompt_text(),
            task=goal,
            plan_text=plan_text,
        )
        outcome = run_react(
            agent=owner,
            prompt=prompt,
            llm=services.llm,
            toolbox=box,
            meter=meter,
            max_steps=max_steps,
        )
        handoff = _handoff(owner, step_id, outcome, draft)
        return {"draft": draft, "usage": meter.to_dict()}, outcome, handoff, box

    def specialist_node(owner: str) -> Callable[[TeamState], dict]:
        def node(state: TeamState) -> dict:
            plan = Plan.model_validate(state["plan"])
            step = next(s for s in plan.steps if s.owner == owner and s.status == "pending")
            updates, outcome, handoff, box = run_specialist(
                state, owner, step.id, step.goal, plan_text_for(plan, owner), shares[owner]
            )
            for s in plan.steps:
                if s.id == step.id:
                    s.status = "done"
            text = (
                f"{len(handoff.fields)} field(s) proposed, {outcome.rejected} rejected, "
                f"{outcome.llm_calls} LLM call(s), {outcome.tool_calls} tool call(s), "
                f"ended by {outcome.ended_by}"
            )
            return {
                **updates,
                **_record_run(state, outcome, box),
                "plan": plan.model_dump(),
                "handoffs": [*state.get("handoffs", []), handoff.model_dump()],
                "node_summaries": _summaries(state, owner, text),
            }

        return node

    def supervisor_review(state: TeamState) -> dict:
        plan = Plan.model_validate(state["plan"])
        handoffs = [HandOff.model_validate(h) for h in state.get("handoffs", [])]
        found = decide_replan(
            plan,
            handoffs,
            state.get("draft", {}),
            state.get("lookups", []),
            state.get("patient_lookups", []),
        )
        new_plan, events = make_replan_events(plan, found, enabled=replan_on)
        acted = [e for e in events if e.acted]
        pending = None
        if acted:
            pending = {"trigger": acted[0].trigger, "step_id": new_plan.steps[-1].id}
        if not events:
            text = "no trigger: hand-offs agree with the plan"
        else:
            text = "; ".join(
                f"{e.trigger} ({'replanned' if e.acted else 'not acted: ' + e.note})"
                for e in events
            )
        return {
            "plan": new_plan.model_dump(),
            "replans": [*state.get("replans", []), *[e.model_dump() for e in events]],
            "replan_pending": pending,
            "node_summaries": _summaries(state, "supervisor_review", text),
        }

    def route_after_review(state: TeamState) -> str:
        return "replan_step" if state.get("replan_pending") else "merge"

    def replan_step(state: TeamState) -> dict:
        plan = Plan.model_validate(state["plan"])
        pending = state["replan_pending"] or {}
        step = next(s for s in plan.steps if s.id == pending.get("step_id"))
        trigger = pending.get("trigger")
        event = next(e for e in state["replans"] if e["acted"])
        out: dict[str, Any] = {}
        if step.executor == "code":
            draft = copy.deepcopy(state.get("draft", {}))
            conflicts = event["tool_result"].get("conflicts", [])
            flagged = []
            for c in conflicts:
                entry = draft.get(c["path"])
                if entry is not None:
                    entry["flag"] = "needs_doctor_check"
                    flagged.append(c["path"])
            out = {"draft": draft, "conflicts": conflicts}
            text = f"flagged {len(flagged)} field(s) for the doctor; record not merged (code step)"
        else:
            targets = event["tool_result"].get("unrecognised", [])
            goal = step.goal
            if trigger == "unrecognised_medicine":
                goal += " Targets: " + "; ".join(f"{t['path']} = {t['name']!r}" for t in targets)
                goal += (
                    ". Use read_lines or search_transcript to re-read the mention, then call "
                    "propose_field for the same path with flag needs_doctor_check."
                )
            updates, outcome, handoff, box = run_specialist(
                state, step.owner, step.id, goal, f"- replan: {goal}", shares["replan"]
            )
            draft = updates["draft"]
            fallback = []
            if trigger == "unrecognised_medicine":
                for t in targets:  # code makes sure the flag is there, whatever the agent did
                    entry = draft.get(t["path"])
                    if entry is not None and entry.get("flag") is None:
                        entry["flag"] = "needs_doctor_check"
                        fallback.append(t["path"])
            out = {
                **updates,
                **_record_run(state, outcome, box),
                "handoffs": [*state.get("handoffs", []), handoff.model_dump()],
            }
            text = (
                f"{outcome.llm_calls} LLM call(s), {outcome.accepted} accepted, "
                f"{outcome.rejected} rejected, ended by {outcome.ended_by}"
                + (f"; code set the flag on {len(fallback)} field(s)" if fallback else "")
            )
        for s in plan.steps:
            if s.id == step.id:
                s.status = "done"
        return {
            **out,
            "plan": plan.model_dump(),
            "replan_pending": None,
            "node_summaries": _summaries(state, "replan_step", text),
        }

    def merge(state: TeamState) -> dict:
        transcript = Transcript.model_validate(state["transcript"])
        result, _ = merge_to_c1(state.get("draft", {}), transcript)
        proposed = len(state.get("draft", {}))
        text = (
            f"{proposed} proposed field(s) -> {len(result.drops)} dropped by the C1 checks; "
            f"{'ok' if result.ok else 'FAILED'}"
        )
        return {
            "status": "extracted" if result.ok else "failed",
            "errors": list(result.errors),
            "prescription": result.prescription.model_dump() if result.prescription else None,
            "raw_prescription": (
                result.raw_prescription.model_dump() if result.raw_prescription else None
            ),
            "c1_result": result.summary(),
            "node_summaries": _summaries(state, "merge", text),
        }

    def team_report(state: TeamState) -> dict:
        package = dict(state.get("review_package") or {})
        plan = state.get("plan", {})
        package["plan_report"] = {
            "initial_plan": state.get("initial_plan"),
            "final_plan": plan,
            "replans": state.get("replans", []),
        }
        package["team_report"] = {
            "handoffs": state.get("handoffs", []),
            "conflicts": state.get("conflicts", []),
            "usage": state.get("usage", {}),
            "budget": config.budget.model_dump(),
            "node_summaries": state.get("node_summaries", []),
            "agent_runs": [
                {
                    k: r[k]
                    for k in (
                        "agent",
                        "ended_by",
                        "llm_calls",
                        "tool_calls",
                        "accepted",
                        "rejected",
                    )
                }
                for r in state.get("agent_runs", [])
            ],
        }
        return {
            "review_package": package,
            "node_summaries": _summaries(
                state, "team_report", "attached plan_report and team_report to the review package"
            ),
        }

    workflow = StateGraph(TeamState)
    workflow.add_node("plan", plan_node)
    workflow.add_node("intake_specialist", specialist_node(INTAKE))
    workflow.add_node("medication_specialist", specialist_node(MEDICATION))
    workflow.add_node("diagnosis_advice_specialist", specialist_node(DIAGNOSIS))
    workflow.add_node("supervisor_review", supervisor_review)
    workflow.add_node("replan_step", replan_step)
    workflow.add_node("merge", merge)
    workflow.add_node("team_report", team_report)
    for name, runnable in downstream.items():
        workflow.add_node(name, runnable)
    workflow.add_edge(START, "plan")
    workflow.add_edge("plan", "intake_specialist")
    workflow.add_edge("intake_specialist", "medication_specialist")
    workflow.add_edge("medication_specialist", "diagnosis_advice_specialist")
    workflow.add_edge("diagnosis_advice_specialist", "supervisor_review")
    workflow.add_conditional_edges(
        "supervisor_review", route_after_review, {"replan_step": "replan_step", "merge": "merge"}
    )
    workflow.add_edge("replan_step", "merge")
    workflow.add_conditional_edges(
        "merge",
        lambda state: "continue" if state["status"] == "extracted" else "finish",
        {"continue": "get_patient_history", "finish": END},
    )
    workflow.add_edge("get_patient_history", "find_medications")
    workflow.add_edge("find_medications", "validate_rules")
    workflow.add_edge("validate_rules", "assemble_review_package")
    workflow.add_edge("assemble_review_package", "team_report")
    workflow.add_edge("team_report", "doctor_approval_gate")
    workflow.add_edge("doctor_approval_gate", END)
    return workflow.compile(checkpointer=checkpointer)


def initial_state(
    request_id: str,
    transcript: Transcript,
    *,
    patient_id: str | None = None,
    approval_required: bool = True,
    doctor_id: str | None = None,
) -> dict[str, Any]:
    return {
        "request_id": request_id,
        "transcript": transcript.model_dump(),
        "approval_required": approval_required,
        "status": "received",
        "errors": [],
        "patient_id": patient_id,
        "doctor_id": doctor_id,
    }
