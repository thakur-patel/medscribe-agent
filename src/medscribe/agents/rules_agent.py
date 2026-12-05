"""Deterministic C2 rule checks that reuse the existing C1 validators."""

from __future__ import annotations

from dataclasses import dataclass

from medscribe.grounding.field_validator import validate_medication_fields
from medscribe.grounding.numeric_validator import validate_prescription_numerics
from medscribe.schemas import Prescription, Transcript


@dataclass(frozen=True)
class DeterministicRulesAgent:
    def run(self, prescription: Prescription | None, transcript: Transcript) -> list[dict]:
        if prescription is None:
            return [{"status": "blocked", "reason": "no validated C1 prescription is available"}]
        findings = [
            *validate_prescription_numerics(prescription),
            *validate_medication_fields(prescription, transcript),
        ]
        return [finding.to_dict() for finding in findings]
