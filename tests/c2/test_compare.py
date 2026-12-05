import json

from eval.compare import compare_runs


def _write_run(path, pipeline, *, field_recall=0.9, med_exact=0.8, cases=("dev-001",)):
    path.mkdir()
    summary = {
        "pipeline": pipeline,
        "split": "dev",
        "timestamp": f"2026-{pipeline}",
        "field_precision": 0.9,
        "field_recall": field_recall,
        "med_exact_recall": med_exact,
        "invented_rate_raw": 0.0,
        "invented_rate_final": 0.0,
        "cost_usd_per_case": 0.01,
        "latency_s_median": 1.0,
        "latency_s_p95": 1.5,
    }
    (path / "summary.json").write_text(json.dumps(summary))
    (path / "cases.jsonl").write_text(
        "".join(json.dumps({"case_id": case_id}) + "\n" for case_id in cases)
    )


def test_comparison_requires_same_cases_and_writes_report(tmp_path):
    c0, c1, c2 = (tmp_path / name for name in ("c0", "c1", "c2"))
    _write_run(c0, "c0")
    _write_run(c1, "c1", field_recall=0.92, med_exact=0.82)
    _write_run(c2, "c2", field_recall=0.92, med_exact=0.84)

    output = compare_runs(c0, c1, c2)

    report = json.loads((output / "comparison.json").read_text())
    assert report["case_count"] == 1
    assert report["c1_gates_vs_c0"]["field_recall_no_regression"] is True
    assert report["c1_gates_vs_c0"]["medication_exact_match_improved"] is True
    assert report["c2_prescription_metrics_vs_c1"]["medication_exact_match_no_regression"] is True
    assert (output / "comparison.md").exists()


def test_comparison_rejects_mismatched_cases(tmp_path):
    c0, c1, c2 = (tmp_path / name for name in ("c0", "c1", "c2"))
    _write_run(c0, "c0")
    _write_run(c1, "c1", cases=("dev-002",))
    _write_run(c2, "c2")

    try:
        compare_runs(c0, c1, c2)
    except ValueError as exc:
        assert "same case IDs" in str(exc)
    else:
        raise AssertionError("comparison accepted different case sets")
