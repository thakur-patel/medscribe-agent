"""Typed objects that move between agents. All validated with Pydantic.

- `AgentStep` / `AgentAction`: what a model returns in one ReAct turn (reason, then actions).
- `Plan` / `PlanStep`: the supervisor's plan. It is data, stored in state, shown to the doctor.
- `HandOff`: what a specialist sends to the supervisor. Specialists never read each other's chat.
- `ReplanEvent`: a record of one replan (trigger, tool evidence, plan before and after).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from medscribe.agents.team.roles import SECTIONS, SPECIALISTS

ToolName = Literal[
    "read_lines",
    "search_transcript",
    "lookup_formulary",
    "get_patient_record",
    "propose_field",
    "finish",
]
FlagName = Literal["unclear", "needs_doctor_check"]


class AgentAction(BaseModel):
    """One tool call. Flat on purpose: model providers' strict JSON mode handles it well.

    Which fields are used depends on `tool`; unused ones are null.
    """

    model_config = ConfigDict(extra="forbid")

    tool: ToolName
    from_id: str | None = None  # read_lines
    to_id: str | None = None  # read_lines
    query: str | None = None  # search_transcript
    name: str | None = None  # lookup_formulary
    path: str | None = None  # propose_field
    value: str | None = None  # propose_field
    evidence_line_ids: list[str] | None = None  # propose_field
    quote: str | None = None  # propose_field
    flag: FlagName | None = None  # propose_field
    open_questions: list[str] | None = None  # finish


class AgentStep(BaseModel):
    """One ReAct turn: a short reason, then a batch of actions run in order."""

    model_config = ConfigDict(extra="forbid")

    thought: str
    actions: list[AgentAction]


# ---- tool inputs (validated before a tool runs) -------------------------------------------------


class ReadLinesIn(BaseModel):
    from_id: str
    to_id: str


class SearchIn(BaseModel):
    query: str = Field(min_length=2)


class FormularyIn(BaseModel):
    name: str = Field(min_length=2)


class PatientRecordIn(BaseModel):
    pass


class ProposeFieldIn(BaseModel):
    path: str
    value: str = Field(min_length=1, max_length=400)
    evidence_line_ids: list[str] = Field(min_length=1)
    quote: str = Field(min_length=2)
    flag: FlagName | None = None


class FinishIn(BaseModel):
    open_questions: list[str] = Field(default_factory=list)


TOOL_INPUTS: dict[str, type[BaseModel]] = {
    "read_lines": ReadLinesIn,
    "search_transcript": SearchIn,
    "lookup_formulary": FormularyIn,
    "get_patient_record": PatientRecordIn,
    "propose_field": ProposeFieldIn,
    "finish": FinishIn,
}


class ToolError(BaseModel):
    """A structured error the agent can read and act on."""

    code: str  # invalid_args, denied, unknown_line, quote_not_found, speaker_rule, ...
    message: str
    hint: str | None = None


class ToolResult(BaseModel):
    tool: str
    ok: bool
    output: dict[str, Any] | None = None
    error: ToolError | None = None


# ---- plan, hand-off, replan ----

Owner = Literal["intake_specialist", "medication_specialist", "diagnosis_advice_specialist"]


class PlanStepOut(BaseModel):
    """The step shape the supervisor model returns."""

    model_config = ConfigDict(extra="forbid")

    owner: Owner
    goal: str
    sections: list[str]
    expected_check: str


class PlanOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    steps: list[PlanStepOut]
    expected_medicines: list[str]


class PlanStep(BaseModel):
    id: str
    owner: str
    goal: str
    sections: list[str]
    expected_check: str
    executor: Literal["agent", "code"] = "agent"
    added_by: Literal["plan", "replan"] = "plan"
    status: Literal["pending", "done", "skipped"] = "pending"

    @field_validator("owner")
    @classmethod
    def _known_owner(cls, value: str) -> str:
        if value not in SPECIALISTS:
            raise ValueError(f"unknown owner {value!r}")
        return value


class Plan(BaseModel):
    version: int = 1
    source: Literal["model", "default"] = "model"
    steps: list[PlanStep]
    expected_medicines: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


def default_plan(notes: list[str] | None = None) -> Plan:
    """The plan used when the supervisor model call fails or is out of budget."""
    goals = {
        "intake_specialist": "Record patient details, complaints, history, allergies, findings.",
        "medication_specialist": "Record every prescribed medicine with each stated attribute.",
        "diagnosis_advice_specialist": "Record diagnosis, investigations, advice and follow-up.",
    }
    return Plan(
        source="default",
        steps=[
            PlanStep(
                id=f"s{i}",
                owner=owner,
                goal=goals[owner],
                sections=list(SECTIONS[owner]),
                expected_check="every proposed field has a verbatim quote from a cited line",
            )
            for i, owner in enumerate(SPECIALISTS, start=1)
        ],
        notes=notes or [],
    )


class ProposedFieldSummary(BaseModel):
    path: str
    value: str
    evidence: list[str]
    quote: str
    flag: str | None = None


class HandOff(BaseModel):
    """A specialist's report to the supervisor."""

    model_config = ConfigDict(extra="forbid")

    from_agent: str
    to_agent: Literal["supervisor"] = "supervisor"
    step_id: str
    sections: list[str]
    fields: list[ProposedFieldSummary]
    open_questions: list[str] = Field(default_factory=list)
    status: Literal["complete", "partial", "budget_exhausted", "failed"]
    llm_calls: int = 0
    tool_calls: int = 0
    rejected: int = 0
    ended_by: str = ""

    @field_validator("from_agent")
    @classmethod
    def _known_sender(cls, value: str) -> str:
        if value not in SPECIALISTS:
            raise ValueError(f"unknown sender {value!r}")
        return value


class ReplanEvent(BaseModel):
    trigger: Literal["unrecognised_medicine", "record_conflict", "open_question"]
    detail: str
    tool_result: dict[str, Any]
    plan_before: list[dict[str, Any]]
    plan_after: list[dict[str, Any]]
    acted: bool = True  # False when replanning is switched off or the limit was already used
    note: str = ""
