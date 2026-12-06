"""Doctor-scoped style preferences. Formatting only. No patient facts, ever.

Design choices that make poisoning and leaks hard:
- A rule is not free text. It is a choice from a closed catalogue (kind + allowed value), so a
  patient or an attacker cannot write new words into memory.
- Rules are namespaced by doctor id. One doctor never sees another doctor's rules.
- A rule is used only when its status is "approved", and only a doctor's call can approve it
  (the API route needs a doctor token). The system may propose, never approve.
- At most one rule per kind, so a doctor has at most len(CATALOGUE) rules.
- Rules are applied by code AFTER extraction and validation (`apply_style`), never by asking the
  model. A first version put the rules in the prompt as hints. The model then wrote values such
  as "TDS" that the grounding check could not support, and those values were dropped
  (Experiment 7). Restyling in code cannot lose or invent a value: it only rewrites an exact,
  already-validated wording, and the evidence and quote stay as they were.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from medscribe.schemas import Prescription

CATALOGUE: dict[str, tuple[str, ...]] = {
    "frequency_style": ("abbreviation", "words"),
    "duration_style": ("digits", "words"),
}
MAX_RULES_PER_DOCTOR = len(CATALOGUE)

_FREQ_WORDS_TO_ABBR = {
    "once a day": "OD",
    "once daily": "OD",
    "one time a day": "OD",
    "twice a day": "BD",
    "twice daily": "BD",
    "two times a day": "BD",
    "three times a day": "TDS",
    "three times daily": "TDS",
    "thrice a day": "TDS",
    "thrice daily": "TDS",
    "four times a day": "QID",
    "four times daily": "QID",
}
_FREQ_ABBR_TO_WORDS = {
    "od": "once a day",
    "bd": "twice a day",
    "bid": "twice a day",
    "tds": "three times a day",
    "tid": "three times a day",
    "qid": "four times a day",
}
_NUMBERS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
_WORD_TO_DIGIT = {w: str(i) for i, w in enumerate(_NUMBERS) if i}
_DIGIT_TO_WORD = {v: k for k, v in _WORD_TO_DIGIT.items()}
_DURATION_WORDS = re.compile(
    r"^(" + "|".join(_WORD_TO_DIGIT) + r")\s+(day|days|week|weeks|month|months)$", re.I
)
_DURATION_DIGITS = re.compile(r"^(\d{1,2})\s+(day|days|week|weeks|month|months)$", re.I)


@dataclass
class StyleRule:
    id: str
    doctor_id: str
    kind: str
    value: str
    status: str  # "proposed" or "approved"
    created_at: str
    approved_by: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class StyleMemory:
    """A small JSON-file store. The file holds rules only; it has no place for patient data."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    # ----- storage -----
    def _load(self) -> list[StyleRule]:
        if not self.path.exists():
            return []
        return [StyleRule(**row) for row in json.loads(self.path.read_text() or "[]")]

    def _save(self, rules: list[StyleRule]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps([r.to_dict() for r in rules], indent=2))

    @staticmethod
    def validate(kind: str, value: str) -> None:
        if kind not in CATALOGUE:
            raise ValueError(f"unknown style kind {kind!r}")
        if value not in CATALOGUE[kind]:
            raise ValueError(f"value {value!r} is not allowed for {kind}")

    # ----- writes -----
    def propose(self, doctor_id: str, kind: str, value: str) -> StyleRule:
        """The system or an assistant may propose. A proposal is never used until approved."""
        return self._put(doctor_id, kind, value, status="proposed", approved_by=None)

    def add_approved(self, doctor_id: str, kind: str, value: str) -> StyleRule:
        """Only the doctor-authenticated route calls this; the doctor's call is the approval."""
        return self._put(doctor_id, kind, value, status="approved", approved_by=doctor_id)

    def approve(self, doctor_id: str, rule_id: str) -> StyleRule:
        with self._lock:
            rules = self._load()
            for rule in rules:
                if rule.id == rule_id and rule.doctor_id == doctor_id:
                    rule.status = "approved"
                    rule.approved_by = doctor_id
                    self._replace_same_kind(rules, rule)
                    self._save(rules)
                    return rule
        raise KeyError(rule_id)

    @staticmethod
    def _replace_same_kind(rules: list[StyleRule], keep: StyleRule) -> None:
        rules[:] = [
            r
            for r in rules
            if r is keep or not (r.doctor_id == keep.doctor_id and r.kind == keep.kind)
        ]

    def _put(
        self, doctor_id: str, kind: str, value: str, *, status: str, approved_by: str | None
    ) -> StyleRule:
        if not doctor_id:
            raise ValueError("doctor_id is required")
        self.validate(kind, value)
        with self._lock:
            rules = self._load()
            rule = StyleRule(
                id=uuid.uuid4().hex[:12],
                doctor_id=doctor_id,
                kind=kind,
                value=value,
                status=status,
                created_at=datetime.now(UTC).isoformat(timespec="seconds"),
                approved_by=approved_by,
            )
            self._replace_same_kind(rules, rule)  # one rule per kind: dedupe and cap
            rules.append(rule)
            self._save(rules)
            return rule

    # ----- reads and deletes -----
    def list(self, doctor_id: str) -> list[StyleRule]:
        return [r for r in self._load() if r.doctor_id == doctor_id]

    def approved(self, doctor_id: str | None) -> list[StyleRule]:
        if not doctor_id:
            return []
        return [r for r in self.list(doctor_id) if r.status == "approved"]

    def delete(self, doctor_id: str, rule_id: str) -> bool:
        with self._lock:
            rules = self._load()
            kept = [r for r in rules if not (r.doctor_id == doctor_id and r.id == rule_id)]
            self._save(kept)
            return len(kept) != len(rules)

    def delete_all(self, doctor_id: str) -> int:
        with self._lock:
            rules = self._load()
            kept = [r for r in rules if r.doctor_id != doctor_id]
            self._save(kept)
            return len(rules) - len(kept)


# ----- applying rules, in code -----
def _match_case(original: str, text: str) -> str:
    return text[:1].upper() + text[1:] if original[:1].isupper() else text


def _restyle_frequency(value: str, style: str) -> str:
    key = re.sub(r"\s+", " ", value.strip().rstrip(".").lower())
    if style == "abbreviation" and key in _FREQ_WORDS_TO_ABBR:
        return _FREQ_WORDS_TO_ABBR[key]
    if style == "words" and key in _FREQ_ABBR_TO_WORDS:
        return _match_case(value, _FREQ_ABBR_TO_WORDS[key])
    return value


def _restyle_duration(value: str, style: str) -> str:
    text = value.strip().rstrip(".")
    if style == "digits":
        match = _DURATION_WORDS.match(text)
        if match:
            return f"{_WORD_TO_DIGIT[match.group(1).lower()]} {match.group(2).lower()}"
    elif style == "words":
        match = _DURATION_DIGITS.match(text)
        if match and match.group(1) in _DIGIT_TO_WORD:
            return _match_case(value, f"{_DIGIT_TO_WORD[match.group(1)]} {match.group(2).lower()}")
    return value


def apply_style(prescription: Prescription, rules: list[StyleRule]) -> Prescription:
    """Return a copy with the approved rules applied to medication frequency and duration.

    Only an exact, known wording is rewritten. Evidence, quote and flag are untouched, so the
    value is as well supported as before. Any other wording is left alone.
    """
    chosen = {r.kind: r.value for r in rules if r.status == "approved"}
    styled = prescription.model_copy(deep=True)
    for med in styled.medications:
        if "frequency_style" in chosen and med.frequency.value:
            med.frequency.value = _restyle_frequency(
                str(med.frequency.value), chosen["frequency_style"]
            )
        if "duration_style" in chosen and med.duration.value:
            med.duration.value = _restyle_duration(
                str(med.duration.value), chosen["duration_style"]
            )
    return styled


def edits_needed(prescription: dict | None, rules: list[StyleRule]) -> int:
    """How many fields a reviewer would have to edit to follow the doctor's approved rules.

    Deterministic, code only. A field is an edit when applying the rules would change it.
    """
    if not prescription:
        return 0
    rx = Prescription.model_validate(prescription)
    styled = apply_style(rx, rules)
    count = 0
    for before, after in zip(rx.medications, styled.medications, strict=True):
        count += int(before.frequency.value != after.frequency.value)
        count += int(before.duration.value != after.duration.value)
    return count
