import json

from eval.compare import noise_check
from eval.repeats import case_passes, combine, pass_stats
from eval.run import run_eval
from medscribe.config import REPO_ROOT
from medscribe.llm import FakeLLM
from medscribe.observability import TraceWriter, TracingLLM, current_case, read_trace
from medscribe.observability.metrics import count_invented, record_run, render_metrics, snapshot
from tests.test_eval import N_DEV, _oracle


def _record(case_id, *, ok=True, field_tp=2, exp=2, invented=0):
    return {
        "case_id": case_id,
        "ok": ok,
        "metrics": {
            "field_tp": field_tp,
            "field_expected": exp,
            "med_exact": 1,
            "med_expected": 1,
            "missing_recalled": 1,
            "missing_expected": 1,
            "raw_invented": invented,
            "final_invented": 0,
            "raw_speaker_violations": 0,
            "final_speaker_violations": 0,
        },
    }


def test_case_pass_definition():
    assert case_passes(_record("a"))
    assert not case_passes(_record("a", ok=False))
    assert not case_passes(_record("a", field_tp=1))
    assert not case_passes(_record("a", invented=1))


def test_pass_hat_k_is_stricter_than_pass_at_1():
    runs = [
        [_record("a"), _record("b")],
        [_record("a"), _record("b", field_tp=1)],
        [_record("a"), _record("b")],
    ]
    stats = pass_stats(runs)
    assert stats["k"] == 3 and stats["cases"] == 2
    assert stats["pass_hat_k"] == 0.5  # only case a passes every time
    assert stats["pass_at_1_mean"] == round((1 + 2 / 3) / 2, 4)
    assert stats["flaky_cases"] == ["b"]


def test_combine_reports_mean_and_spread():
    s = [{"field_recall": 0.9, "cost_usd_total": 1.0}, {"field_recall": 0.8, "cost_usd_total": 1.0}]
    combined = combine(s, [[_record("a")], [_record("a")]])
    assert combined["field_recall"] == 0.85
    assert combined["repeat_stats"]["field_recall"]["min"] == 0.8
    assert combined["repeat_stats"]["field_recall"]["max"] == 0.9
    assert combined["cost_usd_total"] == 2.0 and combined["repeats"] == 2


def test_noise_check_signal_and_noise():
    a = {"field_recall": 0.90, "repeat_stats": {"field_recall": {"min": 0.89, "max": 0.91}}}
    close = {"field_recall": 0.905, "repeat_stats": {"field_recall": {"min": 0.89, "max": 0.92}}}
    far = {"field_recall": 0.95, "repeat_stats": {"field_recall": {"min": 0.94, "max": 0.96}}}
    assert noise_check(a, close)["field_recall"]["verdict"] == "noise"
    assert noise_check(a, far)["field_recall"]["verdict"] == "signal"
    assert noise_check({"field_recall": 0.9}, far)["field_recall"]["verdict"] == "no repeats"


def test_repeats_run_end_to_end_with_trace(tmp_path):
    out = run_eval(
        REPO_ROOT / "eval/configs/c0.yaml", llm=FakeLLM(_oracle), out_root=tmp_path, repeats=2
    )
    summary = json.loads((out / "summary.json").read_text())
    assert summary["repeats"] == 2 and summary["cases"] == N_DEV
    assert summary["pass"]["pass_hat_k"] == 1.0
    assert summary["repeat_stats"]["field_recall"]["std"] == 0.0
    records = [json.loads(line) for line in (out / "cases.jsonl").read_text().splitlines()]
    assert len(records) == 2 * N_DEV and {r["repeat"] for r in records} == {1, 2}
    trace = tmp_path / "traces" / f"{out.name}.jsonl"
    events = read_trace(trace)
    assert {e["stage"] for e in events} >= {"r1.extract.complete", "r2.case"}
    assert all(e["case_id"] for e in events)


def test_single_run_output_is_unchanged(tmp_path):
    out = run_eval(REPO_ROOT / "eval/configs/c0.yaml", llm=FakeLLM(_oracle), out_root=tmp_path)
    summary = json.loads((out / "summary.json").read_text())
    assert "repeats" not in summary and "pass" not in summary
    record = json.loads((out / "cases.jsonl").read_text().splitlines()[0])
    assert "repeat" not in record


def test_trace_stores_hash_not_text(tmp_path):
    writer = TraceWriter("t1", tmp_path, export=False)
    llm = TracingLLM(FakeLLM(["secret patient words"]), writer)
    token = current_case.set("dev-001")
    try:
        llm.complete([{"role": "user", "content": "Priya Nair has a cough"}])
    finally:
        current_case.reset(token)
    raw = writer.path.read_text()
    assert "Priya" not in raw and "secret" not in raw
    event = read_trace(writer.path)[0]
    assert event["case_id"] == "dev-001" and len(event["input_hash"]) == 16


def test_trace_records_errors(tmp_path):
    writer = TraceWriter("t2", tmp_path, export=False)
    llm = TracingLLM(FakeLLM([]), writer)
    try:
        llm.complete([{"role": "user", "content": "x"}])
    except RuntimeError:
        pass
    event = read_trace(writer.path)[0]
    assert event["outcome"] == "error" and "ran out" in event["error"]


def test_metrics_render_and_count():
    before = snapshot().get("medscribe_runs_total[('outcome', 'ok'), ('pipeline', 'unit')]", 0)
    record_run("unit", ok=True, latency_s=1.2, cost_usd=0.01, invented=1, guard_blocks={"x": 2})
    after = snapshot()
    assert after["medscribe_runs_total[('outcome', 'ok'), ('pipeline', 'unit')]"] == before + 1
    text = render_metrics().decode()
    assert "medscribe_invented_fields_total" in text and "medscribe_guard_blocks_total" in text


def test_count_invented_flags_values_without_evidence():
    transcript = {"lines": [{"id": "u01", "speaker": "doctor", "text": "hello"}]}
    rx = {"follow_up": {"value": "1 week", "evidence": [], "flag": None}}
    assert count_invented(rx, transcript) == 1
    ok = {"follow_up": {"value": "1 week", "evidence": ["u01"], "flag": None}}
    assert count_invented(ok, transcript) == 0


def test_show_trace_renders_a_timeline(tmp_path):
    from scripts.show_trace import render

    writer = TraceWriter("t3", tmp_path, export=False)
    writer.record("extract", case_id="dev-001", model="m", input_tokens=10, output_tokens=5)
    writer.record("case", case_id="dev-001", outcome="error", error="boom")
    text = render(read_trace(writer.path), "dev-001")
    assert "extract" in text and "ERR" in text and "boom" in text
