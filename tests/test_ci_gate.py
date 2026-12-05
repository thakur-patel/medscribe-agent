import json

from eval.ci_gate import check_gates, run_gate


def test_gate_passes_with_perfect_oracle():
    _, failures = run_gate()
    assert failures == []


def test_gate_fails_when_a_field_is_invented():
    def degraded(case):
        rx = json.loads(case.expected.model_dump_json())
        rx["follow_up"] = {"value": "invented follow-up", "evidence": [], "flag": None}
        return json.dumps(rx)

    _, failures = run_gate(degraded)
    assert any("invented_rate_raw" in f for f in failures)


def test_check_gates_reports_each_breach():
    gates = {"min": {"field_recall": 0.9}, "max": {"failed_runs": 0}, "min_cases": 5}
    failures = check_gates({"field_recall": 0.8, "failed_runs": 1, "cases": 2}, gates)
    assert len(failures) == 3
