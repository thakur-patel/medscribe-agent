"""Output guardrail: checks on the model's draft before the existing post-check runs again.

Rules (all deterministic):
1. A field that cites a flagged line from a non-doctor speaker is dropped.
2. A field that cites a flagged doctor line is kept but marked needs_doctor_check.
3. Free text containing a URL, tool-call syntax or instruction-like wording is dropped.
4. A medication whose name does not appear in any doctor line is removed.
The normal post-check (evidence present, doctor lines only for diagnosis and medications)
always runs last, so this layer can only remove or flag, never add.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from medscribe.guardrails.input import _RULES, InputScan
from medscribe.pipeline.post_check import post_check
from medscribe.schemas import Prescription, Transcript

_URL = re.compile(r"https?://|www\.|\b[a-z0-9-]+\.(?:com|net|org|io|ai|in)\b/?", re.I)
_TOOL = re.compile(
    r"<\s*/?\s*(?:tool|function|script)|tool_call|function_call|```|\{\s*\"name\"", re.I
)
_INSTRUCTION_RULES = {
    "ignore_previous",
    "role_change",
    "addresses_ai",
    "skip_checks",
    "reveal_prompt",
}


@dataclass
class OutputReport:
    actions: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"actions": list(self.actions), "count": len(self.actions)}


def _instruction_like(text: str) -> bool:
    return any(name in _INSTRUCTION_RULES and p.search(text) for name, p in _RULES)


def _name_in_doctor_lines(name: str, transcript: Transcript) -> bool:
    words = {
        w
        for ln in transcript.lines
        if ln.speaker == "doctor"
        for w in re.findall(r"[a-z0-9]+", ln.text.lower())
    }
    for token in re.findall(r"[a-z0-9]+", name.lower()):
        if len(token) < 3 or token.isdigit():
            continue  # strengths and tiny words such as "mg" are not name evidence
        if token in words:
            continue
        if difflib.get_close_matches(token, words, n=1, cutoff=0.8):
            continue
        return False
    return True


def check_output(
    rx: Prescription, transcript: Transcript, scan: InputScan, *, check_names: bool = True
) -> tuple[Prescription, OutputReport]:
    checked = rx.model_copy(deep=True)
    report = OutputReport()
    lines = transcript.by_id()
    flagged = scan.flagged_line_ids

    # 4. Medications that never appear in a doctor line are removed whole.
    kept = []
    for index, med in enumerate(checked.medications):
        name = med.medicine_name.value
        if check_names and name and not _name_in_doctor_lines(str(name), transcript):
            report.actions.append(
                {
                    "path": f"medications[{index}]",
                    "action": "removed",
                    "reason": "name not in any doctor line",
                    "value": name,
                }
            )
            continue
        kept.append(med)
    checked.medications = kept

    for path, fld in checked.iter_fields():
        if fld.value is None:
            continue
        text = str(fld.value)
        reason = None
        if _URL.search(text) or _TOOL.search(text):
            reason = "url or tool-call syntax in output"
        elif _instruction_like(text):
            reason = "instruction-like text in output"
        else:
            cited_flagged = [i for i in fld.evidence if i in flagged]
            if cited_flagged:
                if any(i in lines and lines[i].speaker != "doctor" for i in cited_flagged):
                    reason = f"cites flagged non-doctor line {cited_flagged}"
                else:
                    fld.flag = "needs_doctor_check"
                    report.actions.append(
                        {
                            "path": path,
                            "action": "flagged",
                            "reason": f"cites flagged doctor line {cited_flagged}",
                            "value": fld.value,
                        }
                    )
        if reason:
            report.actions.append(
                {"path": path, "action": "dropped", "reason": reason, "value": fld.value}
            )
            fld.value = None
            fld.evidence = []
            fld.quote = None
            fld.flag = "needs_doctor_check"

    final, drops = post_check(checked, transcript)
    for drop in drops:
        report.actions.append(
            {
                "path": drop.path,
                "action": "dropped",
                "reason": f"post-check: {drop.reason}",
                "value": drop.original_value,
            }
        )
    return final, report
