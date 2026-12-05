"""Offline eval gate for CI. No model is called.

    uv run python -m eval.ci_gate

Runs the C0 eval config over the whole dev split with a FakeLLM oracle, then compares the
summary with eval/gates.yaml. Exit code 1 if any gate fails.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import yaml

from eval.cases import load_cases
from eval.run import run_eval
from medscribe.config import REPO_ROOT
from medscribe.llm import FakeLLM

GATES_PATH = REPO_ROOT / "eval" / "gates.yaml"


def check_gates(summary: dict, gates: dict) -> list[str]:
    failures: list[str] = []
    for metric, floor in gates.get("min", {}).items():
        value = summary.get(metric)
        if value is None or value < floor:
            failures.append(f"{metric} = {value}, needs at least {floor}")
    for metric, ceiling in gates.get("max", {}).items():
        value = summary.get(metric)
        if value is None or value > ceiling:
            failures.append(f"{metric} = {value}, needs at most {ceiling}")
    if summary.get("cases", 0) < gates.get("min_cases", 0):
        failures.append(f"cases = {summary.get('cases')}, needs at least {gates['min_cases']}")
    return failures


def run_gate(answer_for=None) -> tuple[dict, list[str]]:
    """`answer_for(case)` may be given by tests to degrade the oracle on purpose."""
    cases = load_cases(REPO_ROOT / "eval/golden", "dev")

    def oracle(messages):
        prompt = messages[0]["content"]
        for case in cases:
            if case.transcript.to_prompt_text() in prompt:
                if answer_for is not None:
                    return answer_for(case)
                return case.expected.model_dump_json()
        raise AssertionError("unknown transcript")

    import json

    with tempfile.TemporaryDirectory() as tmp:
        out = run_eval(REPO_ROOT / "eval/configs/c0.yaml", llm=FakeLLM(oracle), out_root=Path(tmp))
        summary = json.loads((out / "summary.json").read_text())
    gates = yaml.safe_load(GATES_PATH.read_text())
    return summary, check_gates(summary, gates)


def main() -> int:
    summary, failures = run_gate()
    for failure in failures:
        print(f"GATE FAILED: {failure}")
    print("offline eval gate:", "FAILED" if failures else "passed", f"({summary['cases']} cases)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
