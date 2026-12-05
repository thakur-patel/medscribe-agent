import json

from eval.cases import load_cases
from eval.run import run_eval
from medscribe.config import REPO_ROOT
from medscribe.llm import FakeLLM
from medscribe.mcp_servers.formulary import EmbeddingTelemetry


def _add_quotes(value, transcript_lines):
    if isinstance(value, dict):
        if "value" in value and value["value"] is not None:
            value["quote"] = " ".join(
                transcript_lines[line_id]
                for line_id in value.get("evidence", [])
                if line_id in transcript_lines
            )
        else:
            for item in value.values():
                _add_quotes(item, transcript_lines)
    elif isinstance(value, list):
        for item in value:
            _add_quotes(item, transcript_lines)


class FakeEmbeddingProvider:
    def __init__(self):
        self.call_count = 0
        self.total_latency_s = 0.0
        self.provider_cost_usd = 0.0

    def embed_texts(self, texts):
        self.call_count += 1
        self.provider_cost_usd += 0.0001
        return [[1.0, 0.0] for _ in texts]

    def telemetry(self):
        return EmbeddingTelemetry(
            self.call_count,
            self.total_latency_s,
            self.provider_cost_usd,
        )


def _oracle(messages):
    prompt = messages[0]["content"]
    for case in load_cases(REPO_ROOT / "eval/golden", "dev"):
        if case.transcript.to_prompt_text() in prompt:
            payload = json.loads(case.expected.model_dump_json())
            transcript_lines = {line.id: line.text for line in case.transcript.lines}
            _add_quotes(payload, transcript_lines)
            return json.dumps(payload)
    raise AssertionError("unknown transcript")


def test_c2_runner_scores_prescription_and_reports_context_costs(tmp_path):
    out = run_eval(
        REPO_ROOT / "eval/configs/c2.yaml",
        llm=FakeLLM(_oracle),
        semantic_llm=FakeLLM(lambda _: "{}"),
        embedding_provider=FakeEmbeddingProvider(),
        out_root=tmp_path,
    )
    summary = json.loads((out / "summary.json").read_text())
    records = [json.loads(line) for line in (out / "cases.jsonl").read_text().splitlines()]

    assert summary["pipeline"] == "c2"
    assert summary["prompt"] == "c1_extract@v2+c2_extract@v1"
    assert summary["cases"] == 10 and summary["failed_runs"] == 0
    assert summary["field_precision"] > 0
    assert summary["field_recall"] > 0
    assert summary["med_exact_recall"] > 0
    assert summary["automatic_substitution"] is False
    assert summary["embedding_index_call_count"] == 1
    assert summary["embedding_query_call_count"] > 0
    assert summary["embedding_provider_cost_usd"] > 0
    assert all(record["pipeline"] == "c2" for record in records)
    assert all(record["automatic_substitution"] is False for record in records)
    assert all("rule_findings" in record for record in records)
    for record in records:
        medications = record["prescription"]["medications"] if record["prescription"] else []
        assert [candidate["prescribed_name"] for candidate in record["medication_candidates"]] == [
            medication["medicine_name"]["value"]
            for medication in medications
            if medication["medicine_name"]["value"]
        ]
