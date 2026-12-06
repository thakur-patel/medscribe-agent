"""Serializable state contract shared by C2 graph nodes."""

from __future__ import annotations

from typing import NotRequired, TypedDict


class C2State(TypedDict):
    request_id: str
    transcript: dict
    approval_required: bool
    status: str
    errors: list[str]
    patient_id: NotRequired[str | None]
    prescription: NotRequired[dict | None]
    raw_prescription: NotRequired[dict | None]
    c1_result: NotRequired[dict]
    patient_record: NotRequired[dict | None]
    medication_candidates: NotRequired[list[dict]]
    rule_findings: NotRequired[list[dict]]
    review_package: NotRequired[dict]
    approval_decision: NotRequired[dict]
    repair_done: NotRequired[bool]
    doctor_id: NotRequired[str | None]
    guardrail_report: NotRequired[dict]
    repair_report: NotRequired[dict]
