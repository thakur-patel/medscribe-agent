"""Offline-testable evaluation case execution for the C2 review workflow."""

from __future__ import annotations

import time
from typing import Any, Protocol

from eval.cases import Case
from eval.checkers import score_case
from medscribe.agents.c1_adapter import C1Adapter
from medscribe.agents.medication_agent import MedicationCandidateAgent
from medscribe.agents.repair_agent import RepairAgent
from medscribe.agents.rules_agent import DeterministicRulesAgent
from medscribe.guardrails.adapter import GuardedC1Adapter
from medscribe.llm import LLM
from medscribe.memory.style import edits_needed
from medscribe.pipeline.c1 import C1DraftResult


class FormularySearcher(Protocol):
    def search(self, query: str, *, top_k: int = 5) -> list[dict[str, object]]: ...


def _telemetry(provider: object | None) -> dict[str, Any]:
    method = getattr(provider, "telemetry", None)
    if not callable(method):
        return {"call_count": 0, "total_latency_s": 0.0, "provider_cost_usd": None}
    value = method()
    return {
        "call_count": value.call_count,
        "total_latency_s": value.total_latency_s,
        "provider_cost_usd": value.provider_cost_usd,
    }


def run_c2_case(
    case: Case,
    extraction_llm: LLM,
    semantic_llm: LLM | None,
    prompt: str,
    searcher: FormularySearcher,
    embedding_provider: object | None,
    *,
    top_k: int,
    semantic_verification: bool,
    repair_prompt: str | None = None,
    guardrails: bool = False,
    style_hints: str | None = None,
    style_rules: list | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    adapter = C1Adapter(
        extraction_llm=extraction_llm,
        semantic_llm=semantic_llm,
        prompt_template=prompt,
        semantic_verification=semantic_verification,
    )
    if style_hints:
        adapter = adapter.with_style_hints(style_hints)
    result: C1DraftResult = (
        GuardedC1Adapter(adapter).run(case.transcript)
        if guardrails
        else adapter.run(case.transcript)
    )
    repair_info: dict[str, Any] | None = None
    if repair_prompt is not None and result.prescription is not None:
        outcome = RepairAgent(extraction_llm, repair_prompt).run(
            result.prescription, case.transcript
        )
        result.prescription = outcome.prescription
        repair_info = outcome.to_dict()
    telemetry_before = _telemetry(embedding_provider)
    candidates = MedicationCandidateAgent(searcher, top_k=top_k).run(result.prescription)
    telemetry_after = _telemetry(embedding_provider)
    rule_findings = DeterministicRulesAgent().run(result.prescription, case.transcript)
    summary = result.summary()
    metrics = score_case(
        case.expected,
        result.prescription,
        result.raw_prescription,
        case.transcript,
    )
    embedding_cost = None
    before_cost = telemetry_before["provider_cost_usd"]
    after_cost = telemetry_after["provider_cost_usd"]
    if before_cost is not None and after_cost is not None:
        embedding_cost = after_cost - before_cost

    if repair_info is not None:
        summary["cost_usd"] = summary["cost_usd"] + repair_info["cost_usd"]
    record = {
        "case_id": case.case_id,
        "tags": case.tags,
        **summary,
        "pipeline": "c2",
        "latency_s": time.perf_counter() - started,
        "metrics": metrics.to_dict(),
        "prescription": result.prescription.model_dump() if result.prescription else None,
        "raw_prescription": (
            result.raw_prescription.model_dump() if result.raw_prescription else None
        ),
        "medication_candidates": candidates,
        "rule_findings": rule_findings,
        "automatic_substitution": False,
        "embedding_query_call_count": (
            telemetry_after["call_count"] - telemetry_before["call_count"]
        ),
        "embedding_query_latency_s": (
            telemetry_after["total_latency_s"] - telemetry_before["total_latency_s"]
        ),
        "embedding_query_provider_cost_usd": embedding_cost,
    }
    if repair_info is not None:
        record["repair"] = repair_info
    if style_rules:
        record["edits_needed"] = edits_needed(record["prescription"], style_rules)
    guard_report = getattr(result, "guardrail_report", None)
    if guard_report is not None:
        record["guardrail_report"] = guard_report
    return record
