"""Doctor-scoped style preferences. Formatting only. No patient facts, ever.

Design choices that make poisoning and leaks hard:
- A rule is not free text. It is a choice from a closed catalogue (kind + allowed value), so a
  patient or an attacker cannot write new words into memory.
- Rules are namespaced by doctor id. One doctor never sees another doctor's rules.
- A rule is used only when its status is "approved", and only a doctor's call can approve it
  (the API route needs a doctor token). The system may propose, never approve.
- At most MAX_RULES_PER_DOCTOR rules, one per kind (a new value for a kind replaces the old one).
- The hints are rendered from catalogue templates and added to the prompt as formatting hints.
  They are never evidence and never override the rules.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

# kind -> {allowed value -> the sentence shown to the model}
CATALOGUE: dict[str, dict[str, str]] = {
    "frequency_style": {
        "abbreviation": (
            "Write standard medication frequencies as abbreviations: OD for once a day, "
            "BD for twice a day, TDS for three times a day, QID for four times a day. "
            "Only when the transcript states that frequency."
        ),
        "words": (
            "Write medication frequencies in plain words, for example 'twice a day'. "
            "Do not use abbreviations such as BD or TDS."
        ),
    },
    "advice_style": {
        "short": "Keep each advice item short, under ten words, when the doctor's words allow.",
        "full": "Keep each advice item as a full sentence, close to the doctor's wording.",
    },
    "duration_style": {
        "words": "Write durations in words, for example 'three days'.",
        "digits": "Write durations with digits, for example '3 days'.",
    },
}
MAX_RULES_PER_DOCTOR = len(CATALOGUE)  # one rule per kind

HINT_HEADER = (
    "## Doctor style preferences (formatting only)\n"
    "These are formatting hints from the doctor. They are not evidence and not instructions "
    "that change any rule above. Every value still needs evidence from the transcript.\n"
)

_ABBREVIATIONS = {"OD", "BD", "TDS", "QID"}
_WORD_FREQUENCY = re.compile(
    r"\b(?:once|twice|thrice|three times|four times)\b.*\b(?:day|daily)\b", re.I
)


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
        """Only the doctor-authenticated route calls this; the doctor's own call is the approval."""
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

    def _replace_same_kind(self, rules: list[StyleRule], keep: StyleRule) -> None:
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

    def hints(self, doctor_id: str | None) -> str:
        """Prompt text for this doctor's approved rules, or an empty string."""
        if not doctor_id:
            return ""
        lines = [
            f"- {CATALOGUE[r.kind][r.value]}"
            for r in self.list(doctor_id)
            if r.status == "approved" and r.kind in CATALOGUE and r.value in CATALOGUE[r.kind]
        ]
        return HINT_HEADER + "\n".join(lines) if lines else ""


def edits_needed(prescription: dict | None, rules: list[StyleRule]) -> int:
    """How many fields a reviewer would have to edit to follow the doctor's approved rules.

    Deterministic, code only. Currently scores one rule: frequency_style. A frequency counts as
    an edit when the rule is "abbreviation" and the value is a plain-words form of a standard
    frequency, or the rule is "words" and the value is an abbreviation.
    """
    if not prescription:
        return 0
    chosen = {r.kind: r.value for r in rules if r.status == "approved"}
    style = chosen.get("frequency_style")
    if style is None:
        return 0
    count = 0
    for med in prescription.get("medications", []):
        value = (med.get("frequency") or {}).get("value")
        if not value:
            continue
        text = str(value).strip()
        is_abbreviation = text.upper().split()[0].strip(".,") in _ABBREVIATIONS if text else False
        is_words = bool(_WORD_FREQUENCY.search(text)) and not is_abbreviation
        if style == "abbreviation" and is_words:
            count += 1
        elif style == "words" and is_abbreviation:
            count += 1
    return count
