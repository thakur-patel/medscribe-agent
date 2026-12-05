"""Deterministic construction of a doctor-review package."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from medscribe.schemas import Prescription


@dataclass(frozen=True)
class PrescriptionAssemblyAgent:
    def run(
        self,
        prescription: Prescription | None,
        raw_prescription: Prescription | None,
        *,
        request_id: str,
        patient_record: dict | None,
        medication_candidates: list[dict],
        rule_findings: list[dict],
        grounding_report: list[dict],
        validation_report: list[dict],
    ) -> dict[str, Any]:
        return {
            "draft_id": request_id,
            "status": "pending_review",
            "version": 1,
            "prescription": prescription.model_dump() if prescription else None,
            "raw_prescription": raw_prescription.model_dump() if raw_prescription else None,
            "patient_record": patient_record,
            "medication_candidates": medication_candidates,
            "rule_findings": rule_findings,
            "grounding_report": grounding_report,
            "validation_report": validation_report,
            "doctor_approval_required": True,
        }
