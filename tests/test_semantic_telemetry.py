import json

from eval.checkers import CaseMetrics
from eval.run import summarize
from medscribe.llm import FakeLLM, LLMResponse
from medscribe.pipeline.c0 import draft as draft_c0
from medscribe.pipeline.c1 import draft_c1
from medscribe.schemas import Medication, Prescription, Transcript


def _transcript():
    return Transcript.model_validate(
        [
            {
                "id": "u01",
                "speaker": "doctor",
                "text": "Take Ibuprofen 400 mg twice daily for three days.",
            }
        ]
    )


def _extraction():
    return Prescription(
        medications=[
            Medication(
                medicine_name={
                    "value": "Ibuprofn",
                    "evidence": ["u01"],
                    "quote": "Take Ibuprofen 400 mg twice daily for three days.",
                    "flag": None,
                }
            )
        ]
    ).model_dump_json()


def _semantic(status="ambiguous"):
    return json.dumps(
        {
            "status": status,
            "cited_line_ids": ["u01"],
            "explanation": "The name remains uncertain.",
        }
    )


class TelemetryLLM(FakeLLM):
    def __init__(
        self,
        *,
        extraction_cost=0.01,
        extraction_provider_cost=0.01,
        extraction_latency=2.0,
        semantic_cost=0.002,
        semantic_provider_cost=0.002,
        semantic_latency=0.5,
    ):
        super().__init__([])
        self.extraction_text = _extraction()
        self.semantic_text = _semantic()
        self.extraction_cost = extraction_cost
        self.extraction_provider_cost = extraction_provider_cost
        self.extraction_latency = extraction_latency
        self.semantic_cost = semantic_cost
        self.semantic_provider_cost = semantic_provider_cost
        self.semantic_latency = semantic_latency
        self.semantic_calls = 0

    def complete(self, messages):
        self.calls.append([dict(message) for message in messages])
        return LLMResponse(
            text=self.extraction_text,
            model="fake",
            cost_usd=self.extraction_cost,
            provider_cost_usd=self.extraction_provider_cost,
            latency_s=self.extraction_latency,
        )

    def complete_semantic(self, messages):
        self.semantic_calls += 1
        self.calls.append([dict(message) for message in messages])
        return LLMResponse(
            text=self.semantic_text,
            model="fake",
            cost_usd=self.semantic_cost,
            provider_cost_usd=self.semantic_provider_cost,
            latency_s=self.semantic_latency,
        )


class FailingSemanticLLM(TelemetryLLM):
    def complete_semantic(self, messages):
        self.semantic_calls += 1
        raise RuntimeError("semantic endpoint unavailable")


def test_semantic_verification_enabled_runs_only_for_ambiguous_findings():
    llm = TelemetryLLM()

    result = draft_c1(_transcript(), llm, "{{TRANSCRIPT}}", semantic_verification=True)

    assert llm.semantic_calls == 1
    assert result.summary()["semantic_call_count"] == 1
    assert result.summary()["semantic_ambiguous"] == 1


def test_semantic_verification_disabled_makes_no_semantic_calls():
    llm = TelemetryLLM()

    result = draft_c1(_transcript(), llm, "{{TRANSCRIPT}}", semantic_verification=False)

    assert llm.semantic_calls == 0
    assert result.semantic_report == []
    assert result.summary()["semantic_call_count"] == 0
    assert result.summary()["semantic_total_cost_usd"] == 0


def test_only_ambiguous_findings_trigger_semantic_calls():
    llm = TelemetryLLM()
    result = draft_c1(_transcript(), llm, "{{TRANSCRIPT}}", semantic_verification=True)

    assert llm.semantic_calls == sum(
        finding["status"] == "ambiguous" and finding["value"] is not None
        for finding in result.validation_report
    )


def test_semantic_api_failure_is_counted_and_has_separate_latency():
    llm = FailingSemanticLLM()

    result = draft_c1(_transcript(), llm, "{{TRANSCRIPT}}", semantic_verification=True)
    summary = result.summary()

    assert summary["semantic_call_count"] == 1
    assert summary["semantic_successful_call_count"] == 0
    assert summary["semantic_api_failure_count"] == 1
    assert summary["semantic_total_cost_usd"] is None
    assert summary["semantic_total_latency_s"] >= 0
    assert summary["semantic_report"][0]["error"] == ("RuntimeError: semantic endpoint unavailable")


def test_cost_and_latency_are_separated_and_combined_totals_reconcile():
    llm = TelemetryLLM()

    result = draft_c1(_transcript(), llm, "{{TRANSCRIPT}}", semantic_verification=True)
    summary = result.summary()

    assert summary["extraction_provider_cost_usd"] == 0.01
    assert summary["semantic_total_cost_usd"] == 0.002
    assert summary["combined_provider_cost_usd"] == 0.012
    assert summary["combined_provider_cost_usd"] == (
        summary["extraction_provider_cost_usd"] + summary["semantic_total_cost_usd"]
    )
    assert summary["extraction_latency_s"] >= 0
    assert summary["semantic_total_latency_s"] == 0.5
    assert summary["combined_end_to_end_latency_s"] == summary["extraction_latency_s"] + 0.5
    assert summary["latency_s"] == summary["combined_end_to_end_latency_s"]
    assert summary["cost_usd"] == 0.012
    assert summary["legacy_combined_cost_usd"] == summary["cost_usd"]


def test_missing_provider_cost_is_unavailable_not_zero():
    llm = TelemetryLLM(
        extraction_cost=0.01,
        extraction_provider_cost=None,
        semantic_cost=0.002,
        semantic_provider_cost=None,
    )

    summary = draft_c1(_transcript(), llm, "{{TRANSCRIPT}}", semantic_verification=True).summary()

    assert summary["extraction_provider_cost_usd"] is None
    assert summary["semantic_total_cost_usd"] is None
    assert summary["semantic_cost_per_call_usd"] is None
    assert summary["combined_provider_cost_usd"] is None
    assert summary["cost_usd"] == 0.012


def test_c1_summary_reports_semantic_status_counts():
    llm = TelemetryLLM()
    result = draft_c1(_transcript(), llm, "{{TRANSCRIPT}}", semantic_verification=True)
    result.semantic_report.extend(
        [
            {
                "status": "supported",
                "call_attempted": True,
                "api_succeeded": True,
                "api_failed": False,
                "provider_cost_usd": 0.001,
                "call_latency_s": 0.1,
            },
            {
                "status": "unsupported",
                "call_attempted": True,
                "api_succeeded": True,
                "api_failed": False,
                "provider_cost_usd": 0.001,
                "call_latency_s": 0.1,
            },
        ]
    )

    summary = result.summary()

    assert summary["semantic_supported"] == 1
    assert summary["semantic_ambiguous"] == 1
    assert summary["semantic_unsupported"] == 1


def test_c0_pipeline_remains_unmodified_and_isolated():
    raw = _extraction()
    llm = FakeLLM([raw])
    result = draft_c0(_transcript(), llm, "{{TRANSCRIPT}}")

    assert result.summary()["pipeline"] == "c0"
    assert "semantic_report" not in result.summary()
    assert len(llm.calls) == 1


def test_eval_summary_aggregates_semantic_call_telemetry():
    metrics = CaseMetrics(**{field: 0 for field in CaseMetrics.__dataclass_fields__}).to_dict()
    report = {
        "status": "supported",
        "call_attempted": True,
        "api_succeeded": True,
        "api_failed": False,
        "provider_cost_usd": 0.003,
        "call_latency_s": 0.6,
    }
    record = {
        "ok": True,
        "attempts": 1,
        "latency_s": 2.0,
        "cost_usd": 0.01,
        "extraction_provider_cost_usd": 0.007,
        "extraction_latency_s": 1.4,
        "semantic_report": [report],
        "metrics": metrics,
    }

    summary = summarize(
        [record],
        {"name": "c1", "split": "dev", "pipeline": "c1"},
    )

    assert summary["semantic_call_count"] == 1
    assert summary["semantic_successful_call_count"] == 1
    assert summary["semantic_api_failure_count"] == 0
    assert summary["semantic_supported_count"] == 1
    assert summary["semantic_total_cost_usd"] == 0.003
    assert summary["semantic_cost_per_call_usd"] == 0.003
    assert summary["semantic_total_latency_s"] == 0.6
    assert summary["extraction_provider_cost_usd"] == 0.007
    assert summary["combined_provider_cost_usd"] == 0.01


def test_semantic_verifier_not_called_when_nothing_is_ambiguous():
    """W0: zero semantic calls in saved C1/C2 runs is by design, not a bug."""
    clean = Prescription(
        medications=[
            Medication(
                medicine_name={
                    "value": "Ibuprofen",
                    "evidence": ["u01"],
                    "quote": "Take Ibuprofen 400 mg twice daily for three days.",
                    "flag": None,
                }
            )
        ]
    ).model_dump_json()
    llm = FakeLLM([clean])
    result = draft_c1(_transcript(), llm, "prompt", semantic_verification=True)
    assert result.semantic_report == []
    assert len(llm.calls) == 1  # only the extraction call
