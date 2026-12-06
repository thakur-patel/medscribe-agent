"""agent_single: one ReAct loop, all tools, the whole prescription. The baseline for E1."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from medscribe.agents.team.budget import Budget, BudgetMeter
from medscribe.agents.team.react import ReactOutcome, render_prompt, run_react
from medscribe.agents.team.roles import SINGLE, TEAM_PERMISSIONS
from medscribe.agents.team.tools import ToolBox
from medscribe.control import ToolGate, ToolPolicy
from medscribe.schemas import Transcript


def make_gate(sink: Any | None = None) -> ToolGate:
    """A ToolGate with the team permission matrix. The budget is the meter, not the gate window."""
    return ToolGate(ToolPolicy(permissions=dict(TEAM_PERMISSIONS), max_calls=10**9), sink)


@dataclass
class SingleResult:
    draft: dict[str, dict]
    outcome: ReactOutcome
    meter: BudgetMeter
    tool_events: list[dict[str, Any]] = field(default_factory=list)
    tool_log: list[dict[str, Any]] = field(default_factory=list)


def run_single(
    transcript: Transcript,
    llm: Any,
    prompt_template: str,
    budget: Budget,
    *,
    formulary: Any | None = None,
    patient_source: Any | None = None,
    patient_id: str | None = None,
    max_steps: int = 12,
    sink: Any | None = None,
) -> SingleResult:
    meter = BudgetMeter(budget)
    gate = make_gate(sink)
    draft: dict[str, dict] = {}
    toolbox = ToolBox(
        transcript=transcript,
        draft=draft,
        gate=gate,
        meter=meter,
        formulary=formulary,
        patient_source=patient_source,
        patient_id=patient_id,
    )
    prompt = render_prompt(
        prompt_template,
        agent=SINGLE,
        transcript_text=transcript.to_prompt_text(),
        task="Build the whole prescription.",
    )
    outcome = run_react(
        agent=SINGLE, prompt=prompt, llm=llm, toolbox=toolbox, meter=meter, max_steps=max_steps
    )
    return SingleResult(draft, outcome, meter, list(gate.events), toolbox.log)
