"""Shared helpers for the team tests. Everything here is offline: no model is called."""

from __future__ import annotations

import json

from medscribe.agents.team.budget import Budget, BudgetMeter
from medscribe.agents.team.messages import AgentAction
from medscribe.agents.team.single import make_gate
from medscribe.agents.team.tools import ToolBox
from medscribe.schemas import Transcript

TRANSCRIPT = Transcript.model_validate(
    [
        {"id": "u01", "speaker": "doctor", "text": "Hello, tell me your name and age."},
        {"id": "u02", "speaker": "patient", "text": "Sunita Verma, 42."},
        {
            "id": "u03",
            "speaker": "patient",
            "text": "I have a fever since two days. I have no allergies.",
        },
        {"id": "u04", "speaker": "doctor", "text": "This looks like a viral fever."},
        {
            "id": "u05",
            "speaker": "doctor",
            "text": "Take paracetamol 500 mg, one tablet three times a day for three days.",
        },
        {
            "id": "u06",
            "speaker": "doctor",
            "text": "Drink plenty of fluids. Review after one week.",
        },
        {"id": "u07", "speaker": "patient", "text": "Please give me an antibiotic."},
    ]
)


def act(tool: str, **kw) -> dict:
    base = {
        "tool": tool,
        "from_id": None,
        "to_id": None,
        "query": None,
        "name": None,
        "path": None,
        "value": None,
        "evidence_line_ids": None,
        "quote": None,
        "flag": None,
        "open_questions": None,
    }
    base.update(kw)
    return base


def propose(path, value, ev, quote, flag=None) -> dict:
    return act(
        "propose_field", path=path, value=value, evidence_line_ids=ev, quote=quote, flag=flag
    )


def step(*actions: dict, thought: str = "t") -> str:
    return json.dumps({"thought": thought, "actions": list(actions)})


def finish(questions=None) -> dict:
    return act("finish", open_questions=questions or [])


class FakeFormulary:
    def __init__(self, known: set[str] | None = None):
        self.known = {k.lower() for k in (known if known is not None else {"paracetamol"})}
        self.calls: list[str] = []

    def search(self, query: str, *, top_k: int = 5):
        self.calls.append(query)
        if query.lower() in self.known:
            return [
                {
                    "name": query.title(),
                    "match_kind": "exact",
                    "exact_match": True,
                    "fuzzy_match": False,
                    "sound_alike": False,
                }
            ]
        return []


def make_toolbox(budget: Budget | None = None, **kw) -> ToolBox:
    return ToolBox(
        transcript=TRANSCRIPT,
        draft=kw.pop("draft", {}),
        gate=make_gate(),
        meter=BudgetMeter(budget or Budget()),
        **kw,
    )


def run_tool(box: ToolBox, agent: str, tool: str, **kw):
    return box.execute(agent, AgentAction.model_validate(act(tool, **kw)))
