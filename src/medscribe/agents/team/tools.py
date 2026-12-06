"""The agent tool set. Typed inputs, structured errors, every call through the ToolGate.

Read tools return data. `propose_field` writes to a DRAFT dictionary, never to the final
prescription: code checks the proposal and accepts or rejects it, and a rejection comes back as
a structured error the agent can use to try again. `finish` only ends the agent's loop.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ValidationError

from medscribe.agents.team.budget import BudgetMeter
from medscribe.agents.team.messages import (
    TOOL_INPUTS,
    AgentAction,
    FinishIn,
    FormularyIn,
    ProposeFieldIn,
    ReadLinesIn,
    SearchIn,
    ToolError,
    ToolResult,
)
from medscribe.agents.team.roles import SECTIONS, TOOL_KINDS
from medscribe.control import ToolDenied, ToolGate
from medscribe.grounding.field_validator import validate_medication_fields
from medscribe.grounding.numeric_validator import validate_prescription_numerics
from medscribe.observability.trace import hash_inputs
from medscribe.pipeline.post_check import speaker_problem
from medscribe.schemas import (
    LIST_SECTIONS,
    MEDICATION_ATTRS,
    Field,
    Medication,
    Prescription,
    Transcript,
)

TOOL_DESCRIPTIONS: dict[str, str] = {
    "read_lines": "read_lines(from_id, to_id): the transcript lines from one line ID to another.",
    "search_transcript": "search_transcript(query): lines containing a word or phrase (no model).",
    "lookup_formulary": (
        "lookup_formulary(name): formulary candidates for a drug name. Candidates only. "
        "It never changes a name."
    ),
    "get_patient_record": (
        "get_patient_record(): the patient's stored record (allergies, history). "
        "Context only. Never copy it into the prescription."
    ),
    "propose_field": (
        "propose_field(path, value, evidence_line_ids, quote, flag): propose one field. "
        "Code checks it and accepts or rejects it."
    ),
    "finish": "finish(open_questions): end your work. Fields you did not propose stay empty.",
}

_PATH = re.compile(
    r"^(?:(?P<pd>patient_details)\.(?P<pd_attr>name|age|gender)"
    r"|(?P<scalar>history_of_present_illness|duration|follow_up)"
    r"|(?P<list>[a-z_]+)\[(?P<li>\d+)\]"
    r"|medications\[(?P<mi>\d+)\]\.(?P<ma>[a-z_]+))$"
)
_PUNCT = " \t\r\n.,;:!?\"'`()"
MAX_ITEMS_PER_SECTION = 20


def _norm(text: str) -> str:
    return " ".join(text.casefold().split()).strip(_PUNCT)


def parse_path(path: str) -> tuple[str, int | None, str | None] | None:
    """Return (section, item index, attribute) or None when the path is not a valid field."""
    m = _PATH.match(path.strip())
    if not m:
        return None
    if m.group("pd"):
        return "patient_details", None, m.group("pd_attr")
    if m.group("scalar"):
        return m.group("scalar"), None, None
    if m.group("mi") is not None:
        attr = m.group("ma")
        if attr not in MEDICATION_ATTRS:
            return None
        return "medications", int(m.group("mi")), attr
    section = m.group("list")
    if section in LIST_SECTIONS:
        return section, int(m.group("li")), None
    return None


def _err(code: str, message: str, hint: str | None = None) -> ToolResult:
    return ToolResult(tool="", ok=False, error=ToolError(code=code, message=message, hint=hint))


def medication_from_draft(draft: dict[str, dict], index: int) -> Medication:
    values: dict[str, Field] = {}
    for attr in MEDICATION_ATTRS:
        entry = draft.get(f"medications[{index}].{attr}")
        if entry:
            values[attr] = Field(
                value=entry["value"],
                evidence=list(entry["evidence"]),
                quote=entry["quote"],
                flag=entry.get("flag"),
            )
    return Medication(**values)


class ToolBox:
    """Runs tools for one agent turn-set. Holds the draft; the caller saves it to state."""

    def __init__(
        self,
        *,
        transcript: Transcript,
        draft: dict[str, dict],
        gate: ToolGate,
        meter: BudgetMeter,
        formulary: Any | None = None,
        patient_source: Callable[[str], dict | None] | None = None,
        patient_id: str | None = None,
    ) -> None:
        self.transcript = transcript
        self.lines = transcript.by_id()
        self.draft = draft
        self.gate = gate
        self.meter = meter
        self.formulary = formulary
        self.patient_source = patient_source
        self.patient_id = patient_id
        self.log: list[dict[str, Any]] = []  # one record per call, no transcript text
        self.lookups: list[dict[str, Any]] = []  # formulary results, for the supervisor
        self.patient_lookups: list[dict[str, Any]] = []

    # ---- entry point ----

    def execute(self, agent: str, action: AgentAction) -> ToolResult:
        tool = action.tool
        self.meter.charge_tool()
        args = {k: v for k, v in action.model_dump().items() if v is not None and k != "tool"}
        digest = hash_inputs(f"{tool}:{sorted(args.items(), key=str)}")
        result = self._run(agent, tool, args)
        result.tool = tool
        self.log.append(
            {
                "agent": agent,
                "tool": tool,
                "kind": TOOL_KINDS[tool],
                "input_hash": digest,
                "ok": result.ok,
                "error": result.error.code if result.error else None,
            }
        )
        return result

    def _run(self, agent: str, tool: str, args: dict[str, Any]) -> ToolResult:
        model: type[BaseModel] = TOOL_INPUTS[tool]
        try:
            parsed = model.model_validate(args)
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:4]
            )
            return _err("invalid_args", problems, f"{tool} needs: {list(model.model_fields)}")
        try:
            if tool == "read_lines":
                assert isinstance(parsed, ReadLinesIn)
                return self._gated(agent, tool, self._read_lines, parsed)
            if tool == "search_transcript":
                assert isinstance(parsed, SearchIn)
                return self._gated(agent, tool, self._search, parsed)
            if tool == "lookup_formulary":
                assert isinstance(parsed, FormularyIn)
                return self._gated(agent, tool, self._lookup, parsed)
            if tool == "get_patient_record":
                return self._gated(agent, tool, self._patient_record, parsed)
            if tool == "propose_field":
                assert isinstance(parsed, ProposeFieldIn)
                return self._gated(agent, tool, lambda p: self._propose(agent, p), parsed)
            assert isinstance(parsed, FinishIn)
            return self._gated(agent, tool, self._finish, parsed)
        except ToolDenied as exc:
            return _err("denied", str(exc), "this tool is not in your permission list")

    def _gated(self, agent: str, tool: str, fn: Callable[[Any], ToolResult], parsed: Any):
        """Run `fn` through the gate. The gate's post-tool hook scrubs instruction-like text."""
        holder: dict[str, ToolResult] = {}

        def inner(p: Any) -> dict[str, Any]:
            holder["result"] = fn(p)
            return holder["result"].model_dump()

        scrubbed = self.gate.call(agent, tool, inner, parsed)
        return ToolResult.model_validate(scrubbed)

    # ---- read tools ----

    def _read_lines(self, p: ReadLinesIn) -> ToolResult:
        ids = [line.id for line in self.transcript.lines]
        if p.from_id not in self.lines or p.to_id not in self.lines:
            bad = [i for i in (p.from_id, p.to_id) if i not in self.lines]
            return _err(
                "unknown_line", f"unknown line ids {bad}", f"valid ids: {ids[0]}..{ids[-1]}"
            )
        a, b = ids.index(p.from_id), ids.index(p.to_id)
        if a > b:
            a, b = b, a
        rows = [
            {"id": ln.id, "speaker": ln.speaker, "text": ln.text}
            for ln in self.transcript.lines[a : b + 1]
        ]
        return ToolResult(tool="read_lines", ok=True, output={"lines": rows[:40]})

    def _search(self, p: SearchIn) -> ToolResult:
        needle = _norm(p.query)
        rows = [
            {"id": ln.id, "speaker": ln.speaker, "text": ln.text}
            for ln in self.transcript.lines
            if needle and needle in _norm(ln.text)
        ]
        return ToolResult(tool="search_transcript", ok=True, output={"lines": rows[:20]})

    def _lookup(self, p: FormularyIn) -> ToolResult:
        if self.formulary is None:
            return _err("unavailable", "no formulary is configured for this run")
        try:
            found = list(self.formulary.search(p.name, top_k=5))
        except Exception as exc:  # a tool failure is data for the agent, not a crash
            return _err("tool_failed", f"{type(exc).__name__}: {exc}"[:200])
        candidates = [
            {
                "name": c.get("name"),
                "match_kind": c.get("match_kind"),
                "exact_match": bool(c.get("exact_match")),
                "fuzzy_match": bool(c.get("fuzzy_match")),
                "sound_alike": bool(c.get("sound_alike")),
            }
            for c in found
        ]
        recognised = any(c["exact_match"] or c["fuzzy_match"] for c in candidates)
        self.lookups.append({"name": p.name, "recognised": recognised, "n": len(candidates)})
        return ToolResult(
            tool="lookup_formulary",
            ok=True,
            output={
                "candidates": candidates,
                "recognised": recognised,
                "candidate_only": True,
                "note": "Candidates only. Do not change the prescribed name.",
            },
        )

    def _patient_record(self, _: BaseModel) -> ToolResult:
        if not self.patient_id or self.patient_source is None:
            self.patient_lookups.append({"found": False, "reason": "no patient id"})
            return ToolResult(
                tool="get_patient_record",
                ok=True,
                output={"found": False, "note": "no patient id for this consultation"},
            )
        try:
            record = self.patient_source(self.patient_id)
        except Exception as exc:
            return _err("tool_failed", f"{type(exc).__name__}: {exc}"[:200])
        if record is None:
            self.patient_lookups.append({"found": False, "reason": "not in store"})
            return ToolResult(tool="get_patient_record", ok=True, output={"found": False})
        shown = {
            k: record.get(k, []) for k in ("allergies", "medical_history", "medication_history")
        }
        self.patient_lookups.append({"found": True, **shown})
        return ToolResult(
            tool="get_patient_record",
            ok=True,
            output={"found": True, "record": shown, "context_only": True},
        )

    def _finish(self, p: FinishIn) -> ToolResult:
        return ToolResult(tool="finish", ok=True, output={"open_questions": p.open_questions})

    # ---- the write tool: propose to the draft -------------------------------------------------

    def _propose(self, agent: str, p: ProposeFieldIn) -> ToolResult:
        parsed = parse_path(p.path)
        if parsed is None:
            return _err(
                "invalid_path",
                f"{p.path!r} is not a field path",
                "examples: patient_details.age, duration, diagnosis[0], medications[0].dose",
            )
        section, index, attr = parsed
        allowed = SECTIONS.get(agent, ())
        if section not in allowed:
            return _err(
                "not_your_section",
                f"{agent} may not write {section}",
                f"your sections: {list(allowed)}",
            )
        unknown = [i for i in p.evidence_line_ids if i not in self.lines]
        if unknown:
            return _err(
                "unknown_line",
                f"unknown evidence ids {unknown}",
                f"valid ids: {list(self.lines)[0]}..{list(self.lines)[-1]}",
            )
        cited = [self.lines[i] for i in p.evidence_line_ids]
        quote_n = _norm(p.quote)
        if not quote_n or not any(quote_n in _norm(line.text) for line in cited):
            return _err(
                "quote_not_found",
                "the quote is not a verbatim part of any cited line",
                "copy the words exactly from one cited line: "
                + " | ".join(f"[{line.id}] {line.text}" for line in cited)[:400],
            )
        value: str | int = p.value.strip()
        if section == "patient_details" and attr == "age":
            digits = re.fullmatch(r"\d{1,3}", str(value))
            if not digits:
                return _err("invalid_value", "age must be a whole number of years", "e.g. 42")
            value = int(value)
        check = Field(value=value, evidence=list(p.evidence_line_ids), quote=p.quote, flag=p.flag)
        problem = speaker_problem(p.path, check, self.lines)
        if problem:
            return _err(
                "speaker_rule",
                f"{section} may cite doctor lines only: {problem}",
                "use only doctor lines for diagnosis and medications",
            )
        if index is not None:
            count = self._item_count(section)
            if index > count:
                return _err(
                    "bad_index",
                    f"{section} has {count} item(s); the next index is {count}",
                    f"use {section}[{count}]",
                )
            if index >= MAX_ITEMS_PER_SECTION:
                return _err("bad_index", "too many items in this section")
        if section == "medications" and attr and attr != "medicine_name":
            if not any(k.startswith(f"medications[{index}].") for k in self.draft):
                return _err(
                    "needs_name_first",
                    f"medications[{index}] has no medicine_name yet",
                    f"propose medications[{index}].medicine_name first",
                )
        if section == "medications" and attr:
            reason = self._medication_problem(int(index or 0), attr, check)
            if reason:
                return _err(
                    "validator",
                    reason,
                    "make the value say only what the quote says, or leave the field empty",
                )
        entry = {
            "value": value,
            "evidence": list(p.evidence_line_ids),
            "quote": p.quote,
            "flag": p.flag,
            "by": agent,
        }
        replaced = p.path in self.draft
        self.draft[p.path] = entry
        return ToolResult(
            tool="propose_field",
            ok=True,
            output={"accepted": True, "path": p.path, "replaced": replaced},
        )

    def _item_count(self, section: str) -> int:
        if section == "medications":
            idx = {
                int(m.group(1)) for k in self.draft if (m := re.match(r"medications\[(\d+)\]\.", k))
            }
            return (max(idx) + 1) if idx else 0
        idx = {int(m.group(1)) for k in self.draft if (m := re.match(rf"{section}\[(\d+)\]$", k))}
        return (max(idx) + 1) if idx else 0

    def _medication_problem(self, index: int, attr: str, new: Field) -> str | None:
        """Run the C1 numeric and field validators on this one medication, as C1 would."""
        scratch = {k: v for k, v in self.draft.items() if k.startswith(f"medications[{index}].")}
        scratch[f"medications[{index}].{attr}"] = {
            "value": new.value,
            "evidence": new.evidence,
            "quote": new.quote,
            "flag": new.flag,
        }
        medication = medication_from_draft(scratch, index)
        rx = Prescription(medications=[medication])
        target = f"medications[0].{attr}"
        findings = [
            *validate_prescription_numerics(rx),
            *validate_medication_fields(rx, self.transcript),
        ]
        for finding in findings:
            if finding.field == target and finding.status == "unsupported":
                return f"rule check failed: {finding.reason}"
        return None
