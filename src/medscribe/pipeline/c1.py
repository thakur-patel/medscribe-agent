"""C1 pipeline: C0 extraction followed by deterministic evidence grounding."""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field, replace
from typing import cast

from medscribe.grounding.field_validator import validate_medication_fields
from medscribe.grounding.medication_matcher import (
    MedicationEntityFinding,
    validate_medication_entity,
)
from medscribe.grounding.normalizers import ValidationFinding
from medscribe.grounding.numeric_validator import validate_prescription_numerics
from medscribe.grounding.semantic_verifier import (
    SemanticCompleter,
    SemanticVerification,
    verify_ambiguous_finding,
)
from medscribe.llm import LLM, LLMResponse
from medscribe.pipeline.c0 import DraftResult
from medscribe.pipeline.c0 import draft as draft_c0
from medscribe.pipeline.evidence_matcher import (
    GroundingFinding,
    apply_grounding,
    assess_prescription,
)
from medscribe.pipeline.post_check import Drop
from medscribe.schemas import Prescription, Transcript


@dataclass
class C1DraftResult(DraftResult):
    grounding_report: list[dict] = field(default_factory=list)
    validation_report: list[dict] = field(default_factory=list)
    semantic_report: list[dict] = field(default_factory=list)
    extraction_calls: list[LLMResponse] = field(default_factory=list)
    extraction_latency_s: float = 0.0
    semantic_verification_enabled: bool = True

    def summary(self) -> dict:
        summary = super().summary()
        statuses = [finding["status"] for finding in self.grounding_report]
        semantic_calls = [finding for finding in self.semantic_report if finding["call_attempted"]]
        semantic_latencies = [finding["call_latency_s"] for finding in semantic_calls]
        semantic_costs = [finding["provider_cost_usd"] for finding in semantic_calls]
        extraction_costs = [call.provider_cost_usd for call in self.extraction_calls]
        semantic_cost_total = _measured_total(semantic_costs)
        extraction_cost_total = _measured_total(extraction_costs)
        summary.update(
            {
                "pipeline": "c1",
                "grounding_report": self.grounding_report,
                "grounding_supported": statuses.count("supported"),
                "grounding_ambiguous": statuses.count("ambiguous"),
                "grounding_unsupported": statuses.count("unsupported"),
                "validation_report": self.validation_report,
                "semantic_report": self.semantic_report,
                "semantic_verification_enabled": self.semantic_verification_enabled,
                "semantic_call_count": len(semantic_calls),
                "semantic_successful_call_count": sum(
                    finding["api_succeeded"] for finding in semantic_calls
                ),
                "semantic_api_failure_count": sum(
                    finding["api_failed"] for finding in semantic_calls
                ),
                "semantic_total_cost_usd": semantic_cost_total,
                "semantic_cost_per_call_usd": (
                    semantic_cost_total / len(semantic_calls)
                    if semantic_calls and semantic_cost_total is not None
                    else None
                ),
                "semantic_total_latency_s": sum(semantic_latencies),
                "semantic_median_latency_s": (
                    statistics.median(semantic_latencies) if semantic_latencies else 0.0
                ),
                "semantic_p95_latency_s": _p95(semantic_latencies),
                "extraction_provider_cost_usd": extraction_cost_total,
                "extraction_latency_s": self.extraction_latency_s,
                "combined_provider_cost_usd": (
                    extraction_cost_total + semantic_cost_total
                    if extraction_cost_total is not None and semantic_cost_total is not None
                    else None
                ),
                "combined_end_to_end_cost_usd": (
                    extraction_cost_total + semantic_cost_total
                    if extraction_cost_total is not None and semantic_cost_total is not None
                    else None
                ),
                "legacy_combined_cost_usd": summary["cost_usd"],
                "combined_end_to_end_latency_s": self.latency_s,
            }
        )
        for status in ("supported", "ambiguous", "unsupported", "missing"):
            summary[f"validation_{status}"] = sum(
                finding["status"] == status for finding in self.validation_report
            )
            summary[f"semantic_{status}"] = sum(
                finding["status"] == status for finding in self.semantic_report
            )
        return summary


def _measured_total(costs: list[float | None]) -> float | None:
    if not costs:
        return 0.0
    if any(cost is None for cost in costs):
        return None
    return sum(cost for cost in costs if cost is not None)


def _p95(values: list[float]) -> float:
    if len(values) < 2:
        return values[0] if values else 0.0
    return statistics.quantiles(values, n=20, method="inclusive")[-1]


def _apply_validation(
    prescription: Prescription,
    findings: list[ValidationFinding | MedicationEntityFinding],
) -> tuple[Prescription, list[Drop]]:
    checked = prescription.model_copy(deep=True)
    fields = dict(checked.iter_fields())
    drops = []

    for finding in findings:
        field = fields.get(finding.field)
        if field is None or field.value is None:
            continue
        if finding.status == "unsupported":
            if not any(drop.path == finding.field for drop in drops):
                drops.append(Drop(finding.field, finding.reason, field.value, list(field.evidence)))
            field.value = None
            field.evidence = []
            field.quote = None
            field.flag = "needs_doctor_check"
        elif finding.status == "ambiguous":
            field.flag = "needs_doctor_check"

    return checked, drops


def draft_c1(
    transcript: Transcript,
    llm: LLM,
    prompt_template: str,
    *,
    semantic_verification: bool = True,
) -> C1DraftResult:
    extracted = draft_c0(transcript, llm, prompt_template)
    findings: list[GroundingFinding] = []
    grounding_drops = []
    validation_findings: list[ValidationFinding | MedicationEntityFinding] = []
    validation_drops = []
    semantic_findings: list[SemanticVerification] = []
    final = extracted.prescription
    extraction_calls = list(extracted.calls)
    extraction_latency_s = extracted.latency_s

    if extracted.raw_prescription is not None and final is not None:
        findings = assess_prescription(extracted.raw_prescription, transcript)
        entity_findings = [
            validate_medication_entity(
                medication.medicine_name.value,
                transcript,
                field=f"medications[{index}].medicine_name",
            )
            for index, medication in enumerate(extracted.raw_prescription.medications)
            if medication.medicine_name.value is not None
        ]
        entity_by_path = {finding.field: finding for finding in entity_findings}
        post_check_drops = {drop.path: drop for drop in extracted.drops}
        findings = [
            replace(finding, status="unsupported", reason=post_check_drops[finding.path].reason)
            if finding.path in post_check_drops
            else replace(finding, status="ambiguous", reason=entity_by_path[finding.path].reason)
            if (
                finding.path in entity_by_path
                and entity_by_path[finding.path].status == "ambiguous"
                and finding.status == "unsupported"
                and finding.quote
                and set(finding.cited_evidence).intersection(finding.matching_evidence)
            )
            else finding
            for finding in findings
        ]

        final = final.model_copy(deep=True)
        final_fields = dict(final.iter_fields())
        for path in post_check_drops:
            if path in final_fields:
                final_fields[path].quote = None
        final, grounding_drops = apply_grounding(final, findings)
        validation_findings = [
            *validate_prescription_numerics(final),
            *validate_medication_fields(final, transcript),
            *entity_findings,
        ]
        if semantic_verification:
            semantic_completer = getattr(llm, "complete_semantic", None)
            completer = cast(SemanticCompleter, llm) if callable(semantic_completer) else None
            semantic_findings = [
                verify_ambiguous_finding(finding, transcript, completer)
                for finding in validation_findings
                if finding.status == "ambiguous" and finding.value is not None
            ]
            for finding in semantic_findings:
                if finding.response is not None:
                    extracted.calls.append(finding.response)
                extracted.latency_s += finding.call_latency_s
        final, validation_drops = _apply_validation(final, validation_findings)

    return C1DraftResult(
        ok=extracted.ok,
        prescription=final,
        raw_prescription=extracted.raw_prescription,
        drops=[*extracted.drops, *grounding_drops, *validation_drops],
        errors=list(extracted.errors),
        attempts=extracted.attempts,
        calls=list(extracted.calls),
        latency_s=extracted.latency_s,
        grounding_report=[finding.to_dict() for finding in findings],
        validation_report=[finding.to_dict() for finding in validation_findings],
        semantic_report=[finding.to_dict() for finding in semantic_findings],
        extraction_calls=extraction_calls,
        extraction_latency_s=extraction_latency_s,
        semantic_verification_enabled=semantic_verification,
    )
