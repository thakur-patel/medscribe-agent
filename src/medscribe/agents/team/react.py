"""A bounded ReAct loop: the model reasons, acts through tools, reads the result, repeats.

The model never writes to the prescription. It proposes through `propose_field`, and code
accepts or rejects. The loop is bounded by:
- a step cap for this agent (its share of the budget),
- the shared `BudgetMeter` (LLM calls, tool calls, input tokens, wall time),
- loop checks done in code: an identical call a second time is refused, and two steps in a row
  with no progress end the run.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from medscribe.agents.team.budget import BudgetMeter, estimate_tokens
from medscribe.agents.team.llm_step import complete_structured, parse_model
from medscribe.agents.team.messages import AgentAction, AgentStep, ToolError, ToolResult
from medscribe.agents.team.roles import SECTIONS, TEAM_PERMISSIONS
from medscribe.agents.team.tools import TOOL_DESCRIPTIONS, ToolBox
from medscribe.llm import Message
from medscribe.observability.trace import hash_inputs

MAX_ACTIONS_PER_STEP = 60
MAX_OBSERVATION_CHARS = 6000


@dataclass
class ReactOutcome:
    agent: str
    ended_by: str  # finish, budget:<limit>, step_cap, no_progress, llm_error, parse_error
    steps: int = 0
    llm_calls: int = 0
    tool_calls: int = 0
    accepted: int = 0
    rejected: int = 0
    duplicate_calls: int = 0
    denied_calls: int = 0
    open_questions: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)  # one per step, no transcript text

    def to_dict(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


def render_prompt(
    template: str, *, agent: str, transcript_text: str, task: str, plan_text: str = ""
) -> str:
    tools = "\n".join(
        f"- {TOOL_DESCRIPTIONS[t]}" for t in TOOL_DESCRIPTIONS if t in TEAM_PERMISSIONS[agent]
    )
    sections = ", ".join(SECTIONS.get(agent, ()))
    return (
        template.replace("{{TOOLS}}", tools)
        .replace("{{SECTIONS}}", sections)
        .replace("{{PLAN}}", plan_text)
        .replace("{{TASK}}", task)
        .replace("{{TRANSCRIPT}}", transcript_text)
    )


def _observation(results: list[dict[str, Any]], note: str = "") -> str:
    text = json.dumps({"results": results, "note": note}, ensure_ascii=False)
    if len(text) > MAX_OBSERVATION_CHARS:
        text = text[:MAX_OBSERVATION_CHARS] + '..."truncated"}'
    return text


def run_react(
    *,
    agent: str,
    prompt: str,
    llm: Any,
    toolbox: ToolBox,
    meter: BudgetMeter,
    max_steps: int,
) -> ReactOutcome:
    out = ReactOutcome(agent=agent, ended_by="step_cap")
    messages: list[Message] = [{"role": "user", "content": prompt}]
    seen: set[str] = set()
    idle_steps = 0
    parse_failures = 0

    for step_no in range(1, max_steps + 1):
        reason = meter.check_llm(estimate_tokens(messages))
        if reason:
            out.ended_by = f"budget:{reason}"
            return out
        try:
            response = complete_structured(llm, messages, "agent_step", AgentStep)
        except Exception as exc:  # provider failure: end this agent, keep what it proposed
            out.ended_by = "llm_error"
            out.errors.append(f"{type(exc).__name__}: {exc}"[:200])
            return out
        meter.charge_llm(response.input_tokens, response.output_tokens, response.cost_usd)
        sink = toolbox.gate.sink
        if sink is not None:
            sink.record(
                "agent.llm",
                agent=agent,
                step=step_no,
                model=response.model,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                cost_usd=response.cost_usd,
                latency_s=response.latency_s,
            )
        out.llm_calls += 1
        out.steps = step_no
        messages.append({"role": "assistant", "content": response.text})

        try:
            step = parse_model(response.text, AgentStep)
        except ValueError as exc:
            parse_failures += 1
            out.errors.append(str(exc)[:200])
            out.events.append({"step": step_no, "parse_error": True})
            if parse_failures >= 2:
                out.ended_by = "parse_error"
                return out
            messages.append(
                {
                    "role": "user",
                    "content": _observation([], f"Your reply was rejected: {exc}. Reply again."),
                }
            )
            continue
        parse_failures = 0

        results: list[dict[str, Any]] = []
        progress = False
        finished: AgentAction | None = None
        rejected_in_step = 0
        stopped_for_budget: str | None = None
        for action in step.actions[:MAX_ACTIONS_PER_STEP]:
            budget_reason = meter.check_tool()
            if budget_reason:
                stopped_for_budget = budget_reason
                break
            key = hash_inputs(json.dumps(action.model_dump(), sort_keys=True))
            if key in seen and action.tool != "finish":
                out.duplicate_calls += 1
                results.append(
                    ToolResult(
                        tool=action.tool,
                        ok=False,
                        error=ToolError(
                            code="duplicate_call",
                            message="this exact call was already made",
                            hint="change the arguments or call finish",
                        ),
                    ).model_dump()
                )
                continue
            seen.add(key)
            if action.tool == "finish":
                finished = action
                results.append({"tool": "finish", "ok": True})
                break
            result = toolbox.execute(agent, action)
            out.tool_calls += 1
            if result.error and result.error.code == "denied":
                out.denied_calls += 1
            if action.tool == "propose_field":
                if result.ok:
                    out.accepted += 1
                    progress = True
                else:
                    out.rejected += 1
                    rejected_in_step += 1
            elif result.ok:
                progress = True
            results.append(result.model_dump(exclude_none=True))

        out.events.append(
            {
                "step": step_no,
                "actions": len(step.actions),
                "accepted": sum(1 for r in results if r.get("tool") == "propose_field" and r["ok"]),
                "rejected": rejected_in_step,
            }
        )
        if stopped_for_budget:
            out.ended_by = f"budget:{stopped_for_budget}"
            return out
        if finished is not None:
            if rejected_in_step and step_no < max_steps and not meter.check_llm():
                # Do not end while the agent still has rejected proposals it could fix.
                results.append({"note": "finish deferred: fix the rejected proposals first"})
                messages.append({"role": "user", "content": _observation(results)})
                continue
            out.open_questions = list(finished.open_questions or [])
            out.ended_by = "finish"
            return out
        idle_steps = 0 if progress else idle_steps + 1
        if idle_steps >= 2:
            out.ended_by = "no_progress"
            return out
        messages.append({"role": "user", "content": _observation(results)})
    return out
