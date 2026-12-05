"""Optional patient-record lookup; retrieved history is context, never auto-merged."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class PatientRecordSearch(Protocol):
    def get_patient_record(self, patient_id: str) -> dict[str, Any] | None: ...


@dataclass(frozen=True)
class PatientHistoryAgent:
    record_search: PatientRecordSearch

    def run(self, patient_id: str | None) -> dict[str, Any] | None:
        if not patient_id:
            return None
        record = self.record_search.get_patient_record(patient_id)
        if record is None:
            return None
        return {
            "patient_id": patient_id,
            "record": record,
            "auto_merged_into_prescription": False,
            "doctor_review_required": True,
        }
