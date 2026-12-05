"""Bounded repair of medication details the extraction missed or garbled.

The model only proposes. Code decides:
- the closed list of repairable attributes is fixed (REPAIRABLE);
- the model sees only one medication's nearby lines;
- a proposal is applied only if it cites doctor lines near the medication, quotes a cited line
  word for word, and passes the numeric and field-placement validators;
- after applying, the whole prescription goes through the post-check again, and any repaired
  field that fails is put back to its earlier state;
- at most `max_attempts` rounds (default 2). Anything unresolved stays as it was.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from medscribe.grounding.field_validator import validate_medication_fields
from medscribe.grounding.numeric_validator import validate_numeric_field
from medscribe.llm import LLM, LLMResponse
from medscribe.pipeline.post_check import post_check
from medscribe.schemas import Field, Prescription, Transcript

REPAIRABLE = ("strength", "dose", "frequency", "duration", "route")
_NUMERIC = {"strength", "dose", "frequency", "duration"}
MAX_LINES_IN_PROMPT = 8
MAX_VALUE_CHARS = 80

# A missing field is only worth a model call when the nearby doctor lines contain a hint of it.
_HINTS = {
    "strength": re.compile(r"\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|%)", re.I),
    "dose": re.compile(
        r"\d|tablet|capsule|\btab\b|drop|puff|spoon|sachet|\bone\b|\btwo\b|half", re.I
    ),
    "frequency": re.compile(
        r"daily|once|twice|thrice|times|morning|night|evening|every|hourly|a day|per day"
        r"|\b(?:bd|od|tds|qid|sos|hs)\b",
        re.I,
    ),
    "duration": re.compile(r"\bday|\bweek|\bmonth", re.I),
    "route": re.compile(r"oral|by mouth|nasal|topical|inject|inhal|intraven|intramusc|apply", re.I),
}


# Seen in the first dev run: the model put "500 mg" (the strength) into `dose`.
_STRENGTH_UNIT = re.compile(r"\d\s*(?:mg|mcg|µg|g|iu|%)(?![a-z])", re.I)


class RepairProposal(BaseModel):
    attribute: str
    value: str | None = None
    evidence: list[str] = []
    quote: str | None = None


class RepairResponse(BaseModel):
    proposals: list[RepairProposal]


@dataclass
class RepairRecord:
    path: str
    attempt: int
    status: str  # applied | rejected | not_stated | reverted
    reason: str = ""
    value: str | None = None
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "attempt": self.attempt,
            "status": self.status,
            "reason": self.reason,
            "value": self.value,
            "evidence": list(self.evidence),
        }


@dataclass
class RepairOutcome:
    prescription: Prescription | None
    records: list[RepairRecord] = field(default_factory=list)
    calls: list[LLMResponse] = field(default_factory=list)
    attempts_used: int = 0
    latency_s: float = 0.0

    @property
    def cost_usd(self) -> float:
        return sum(c.cost_usd for c in self.calls)

    @property
    def applied(self) -> list[RepairRecord]:
        """Applied repairs that were not later reverted by the post-check or validators."""
        reverted = {r.path for r in self.records if r.status == "reverted"}
        return [r for r in self.records if r.status == "applied" and r.path not in reverted]

    def to_dict(self) -> dict:
        return {
            "attempts_used": self.attempts_used,
            "records": [r.to_dict() for r in self.records],
            "applied": len(self.applied),
            "calls": len(self.calls),
            "cost_usd": self.cost_usd,
            "latency_s": self.latency_s,
        }


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.casefold()).strip()


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.casefold())


def _mentions(name_tokens: list[str], text: str) -> bool:
    line_tokens = set(_tokens(text))
    return bool(name_tokens) and all(token in line_tokens for token in name_tokens)


def window_for(name: str, transcript: Transcript, radius: int = 1) -> list[str]:
    """IDs of lines that mention the medication, plus `radius` lines either side (capped)."""
    name_tokens = _tokens(name)
    hits = [i for i, ln in enumerate(transcript.lines) if _mentions(name_tokens, ln.text)]
    keep: list[int] = []
    for i in hits:
        for j in range(max(0, i - radius), min(len(transcript.lines), i + radius + 1)):
            if j not in keep:
                keep.append(j)
    keep.sort()
    return [transcript.lines[j].id for j in keep][:MAX_LINES_IN_PROMPT]


def find_targets(
    rx: Prescription, transcript: Transcript
) -> dict[int, tuple[list[str], list[str]]]:
    """Map medication index -> (attributes to repair, window line IDs). Closed list only."""
    lines = transcript.by_id()
    targets: dict[int, tuple[list[str], list[str]]] = {}
    for index, med in enumerate(rx.medications):
        name = med.medicine_name.value
        if not name:
            continue
        window = window_for(str(name), transcript)
        doctor_text = " ".join(lines[i].text for i in window if lines[i].speaker == "doctor")
        attrs = []
        for attr in REPAIRABLE:
            f = getattr(med, attr)
            if f.value is None and _HINTS[attr].search(doctor_text):
                attrs.append(attr)
            elif f.value is not None and f.flag == "needs_doctor_check":
                attrs.append(attr)
        if attrs and window:
            targets[index] = (attrs, window)
    return targets


def build_messages(
    template: str,
    medication: str,
    attrs: list[str],
    window: list[str],
    transcript: Transcript,
    feedback: str,
) -> list[dict[str, str]]:
    lines = transcript.by_id()
    body = "\n".join(f"[{i}] {lines[i].speaker}: {lines[i].text}" for i in window)
    text = (
        template.replace("{{MEDICATION}}", medication)
        .replace("{{TARGETS}}", ", ".join(attrs))
        .replace("{{FEEDBACK}}", feedback)
        .replace("{{LINES}}", body)
    )
    return [{"role": "user", "content": text}]


def parse_response(text: str) -> RepairResponse:
    stripped = text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, re.DOTALL)
    if match:
        stripped = match.group(1)
    return RepairResponse.model_validate(json.loads(stripped))


def validate_proposal(
    path: str,
    attribute: str,
    proposal: RepairProposal,
    window: list[str],
    medication: str,
    transcript: Transcript,
) -> str | None:
    """Return why a proposal is rejected, or None if code accepts it."""
    lines = transcript.by_id()
    value = (proposal.value or "").strip()
    if not value:
        return "empty value"
    if len(value) > MAX_VALUE_CHARS:
        return "value too long"
    if not proposal.evidence:
        return "no evidence cited"
    for line_id in proposal.evidence:
        if line_id not in lines:
            return f"unknown evidence id {line_id}"
        if line_id not in window:
            return f"evidence {line_id} is outside the medication window"
        if lines[line_id].speaker != "doctor":
            return f"evidence {line_id} is not a doctor line"
    quote = (proposal.quote or "").strip()
    if not quote:
        return "no quote"
    cited_text = _norm(" ".join(lines[i].text for i in proposal.evidence))
    if _norm(quote) not in cited_text:
        return "quote is not word for word in the cited lines"
    name_tokens = _tokens(medication)
    ordered = [ln.id for ln in transcript.lines]
    near_name = False
    for line_id in proposal.evidence:
        position = ordered.index(line_id)
        previous = transcript.lines[position - 1].text if position > 0 else ""
        if _mentions(name_tokens, lines[line_id].text) or _mentions(name_tokens, previous):
            near_name = True
    if not near_name:
        return "cited lines are not about this medication"
    if attribute == "dose" and _STRENGTH_UNIT.search(value):
        return "a mass or percent amount is a strength, not a dose"
    candidate = Field[str](value=value, evidence=list(proposal.evidence), quote=quote, flag=None)
    if attribute in _NUMERIC:
        finding = validate_numeric_field(path, candidate, attribute)
        if finding.status == "unsupported":
            return f"numeric check failed: {finding.reason}"
    elif not set(_tokens(value)).issubset(set(_tokens(quote))):
        return "value is not contained in the quote"
    return None


@dataclass
class RepairAgent:
    llm: LLM
    prompt_template: str
    max_attempts: int = 2

    def _call(self, messages: list[dict[str, str]]) -> LLMResponse:
        completer = getattr(self.llm, "complete_repair", None)
        return completer(messages) if callable(completer) else self.llm.complete(messages)

    def run(self, prescription: Prescription | None, transcript: Transcript) -> RepairOutcome:
        started = time.perf_counter()
        if prescription is None:
            return RepairOutcome(prescription=None)
        outcome = RepairOutcome(prescription=prescription.model_copy(deep=True))
        rx = outcome.prescription
        assert rx is not None
        pending = {i: (list(a), w) for i, (a, w) in find_targets(rx, transcript).items()}
        feedback: dict[str, str] = {}
        originals: dict[str, Field] = {}

        for attempt in range(1, self.max_attempts + 1):
            if not pending:
                break
            outcome.attempts_used = attempt
            next_pending: dict[int, tuple[list[str], list[str]]] = {}
            for index, (attrs, window) in pending.items():
                med = rx.medications[index]
                name = str(med.medicine_name.value)
                note = "\n".join(feedback[a] for a in feedback if a.startswith(f"{index}:"))
                messages = build_messages(
                    self.prompt_template,
                    name,
                    attrs,
                    window,
                    transcript,
                    ("Earlier problems with your answer:\n" + note) if note else "",
                )
                try:
                    response = self._call(messages)
                except Exception as exc:  # provider failure: leave the draft as it was
                    outcome.records.append(
                        RepairRecord(
                            f"medications[{index}]", attempt, "rejected", f"call failed: {exc}"
                        )
                    )
                    continue
                outcome.calls.append(response)
                try:
                    parsed = parse_response(response.text)
                except (json.JSONDecodeError, ValidationError) as exc:
                    outcome.records.append(
                        RepairRecord(
                            f"medications[{index}]",
                            attempt,
                            "rejected",
                            f"unreadable answer: {exc}"[:200],
                        )
                    )
                    next_pending[index] = (attrs, window)
                    continue
                by_attr = {p.attribute: p for p in parsed.proposals}
                retry: list[str] = []
                for attr in attrs:
                    path = f"medications[{index}].{attr}"
                    proposal = by_attr.get(attr)
                    if proposal is None or proposal.value is None:
                        outcome.records.append(RepairRecord(path, attempt, "not_stated"))
                        continue
                    reason = validate_proposal(path, attr, proposal, window, name, transcript)
                    if reason is not None:
                        outcome.records.append(
                            RepairRecord(path, attempt, "rejected", reason, proposal.value)
                        )
                        feedback[f"{index}:{attr}"] = f"- {attr}: {reason}"
                        retry.append(attr)
                        continue
                    target = getattr(med, attr)
                    originals.setdefault(path, target.model_copy(deep=True))
                    target.value = proposal.value.strip()
                    target.evidence = list(proposal.evidence)
                    target.quote = proposal.quote
                    target.flag = None
                    outcome.records.append(
                        RepairRecord(
                            path, attempt, "applied", "", target.value, list(proposal.evidence)
                        )
                    )
                if retry:
                    next_pending[index] = (retry, window)
            rx = self._recheck(rx, transcript, originals, outcome, attempt)
            outcome.prescription = rx
            pending = next_pending

        outcome.latency_s = time.perf_counter() - started
        return outcome

    def _recheck(
        self,
        rx: Prescription,
        transcript: Transcript,
        originals: dict[str, Field],
        outcome: RepairOutcome,
        attempt: int,
    ) -> Prescription:
        """Post-check and validators run again. A repaired field that fails goes back."""
        applied_paths = {r.path for r in outcome.records if r.status == "applied"}
        bad: dict[str, str] = {}
        checked, drops = post_check(rx, transcript)
        for drop in drops:
            if drop.path in applied_paths:
                bad[drop.path] = f"post-check: {drop.reason}"
        for finding in validate_medication_fields(rx, transcript):
            if finding.field in applied_paths and finding.status == "unsupported":
                bad[finding.field] = f"field check: {finding.reason}"
        if not bad:
            return checked
        fields = dict(rx.iter_fields())
        for path, reason in bad.items():
            original = originals[path]
            target = fields[path]
            target.value = original.value
            target.evidence = list(original.evidence)
            target.quote = original.quote
            target.flag = original.flag
            outcome.records.append(RepairRecord(path, attempt, "reverted", reason))
        final, _ = post_check(rx, transcript)
        return final
