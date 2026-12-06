"""Turn accepted proposals into a Prescription, then run the SAME C1 checks as the other paths.

`merge_to_c1` writes the assembled prescription as JSON and feeds it to `draft_c1` through a
replay LLM that returns that JSON. So parsing, the post-check, evidence grounding and the
numeric and field validators are the existing code, not a copy. The replay makes no model call.
"""

from __future__ import annotations

import json
import re
from typing import Any

from medscribe.agents.team.tools import parse_path
from medscribe.llm import LLMResponse, Message
from medscribe.pipeline.c1 import C1DraftResult, draft_c1
from medscribe.schemas import Field, Medication, Prescription, Transcript


class ReplayLLM:
    """Returns one fixed answer. Used only to push the assembled draft through draft_c1."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def complete(self, messages: list[Message]) -> LLMResponse:
        _ = messages
        self.calls += 1
        return LLMResponse(text=self.text, model="replay")


def _field(entry: dict[str, Any]) -> Field:
    return Field(
        value=entry["value"],
        evidence=list(entry["evidence"]),
        quote=entry.get("quote"),
        flag=entry.get("flag"),
    )


def build_prescription(draft: dict[str, dict]) -> Prescription:
    """Assemble from proposals. Anything not proposed keeps the default: empty and `missing`."""
    data: dict[str, Any] = {"patient_details": {}, "medications": []}
    lists: dict[str, dict[int, Field]] = {}
    meds: dict[int, dict[str, Field]] = {}
    for path, entry in draft.items():
        parsed = parse_path(path)
        if parsed is None:
            continue
        section, index, attr = parsed
        if section == "patient_details" and attr:
            data["patient_details"][attr] = _field(entry)
        elif section == "medications" and attr is not None and index is not None:
            meds.setdefault(index, {})[attr] = _field(entry)
        elif index is not None:
            lists.setdefault(section, {})[index] = _field(entry)
        else:
            data[section] = _field(entry)
    for section, items in lists.items():
        data[section] = [items[i] for i in sorted(items)]
    data["medications"] = [Medication(**meds[i]) for i in sorted(meds)]
    return Prescription.model_validate(data)


def merge_to_c1(draft: dict[str, dict], transcript: Transcript) -> tuple[C1DraftResult, str]:
    prescription = build_prescription(draft)
    text = json.dumps(prescription.model_dump())
    llm = ReplayLLM(text)
    # Semantic verification is off: it would call a second model. Grounding and validators run.
    result = draft_c1(transcript, llm, "{{TRANSCRIPT}}", semantic_verification=False)
    return result, text


_ITEM = re.compile(r"\[(\d+)\]")


def proposals_by_section(draft: dict[str, dict], sections: tuple[str, ...]) -> list[dict]:
    rows = []
    for path, entry in draft.items():
        parsed = parse_path(path)
        if parsed and parsed[0] in sections:
            rows.append(
                {
                    "path": path,
                    "value": str(entry["value"]),
                    "evidence": list(entry["evidence"]),
                    "quote": entry["quote"],
                    "flag": entry.get("flag"),
                }
            )
    return rows
