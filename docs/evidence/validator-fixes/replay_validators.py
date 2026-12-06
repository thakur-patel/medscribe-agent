"""Replay saved raw model outputs through the C1 validators. No model calls.

    uv run python docs/evidence/validator-fixes/replay_validators.py [--repro] [--out DIR]

The model answer is read from `raw_prescription` in each saved case record and handed to the
real `draft_c1` through a fake LLM, so grounding, the numeric validator, the field validator
and the entity check all run exactly as in C1. The semantic verifier (a model call) is off,
so "before" and "after" are compared on the same footing.
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

from eval.cases import load_cases
from eval.checkers import score_case
from medscribe.config import REPO_ROOT
from medscribe.llm import FakeLLM
from medscribe.pipeline.c1 import draft_c1
from medscribe.schemas import Prescription

RUNS = {
    "c1": ["20261206-035317-c1", "20261206-052657-c1", "20261206-052701-c1"],
    "c2": ["20261206-040843-c2", "20261206-040846-c2", "20261206-040850-c2"],
}
REPRO = {
    "dev-037": ("dose", "frequency", "duration"),
    "dev-039": ("dose", "duration"),
    "dev-040": ("duration",),
    "dev-010": ("frequency",),
    "dev-014": ("frequency",),
    "dev-003": ("dose",),
}


def replay_case(case, record) -> tuple[Prescription, list]:
    raw = json.dumps(record["raw_prescription"])
    result = draft_c1(case.transcript, FakeLLM([raw]), "{{TRANSCRIPT}}", semantic_verification=False)
    return result.prescription, result.drops


def _wrong_values(case, final: Prescription, raw: Prescription) -> list[str]:
    """Medication values present in `final` that checker v2 does not credit."""
    return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repro", action="store_true")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    cases = {c.case_id: c for c in load_cases(REPO_ROOT / "eval/golden", "dev")}
    results_dir = REPO_ROOT / "eval/results"
    out = {}
    for pipe, runs in RUNS.items():
        for run in runs:
            for line in (results_dir / run / "cases.jsonl").read_text().splitlines():
                rec = json.loads(line)
                case = cases[rec["case_id"]]
                final, drops = replay_case(case, rec)
                if args.repro and rec["case_id"] in REPRO and run == RUNS[pipe][0]:
                    for d in drops:
                        for attr in REPRO[rec["case_id"]]:
                            if d.path.endswith("." + attr):
                                print(f"{pipe} {rec['case_id']} {d.path} dropped {d.original_value!r}: {d.reason}")
                m = score_case(case.expected, final, Prescription.model_validate(rec["raw_prescription"]), case.transcript)
                out.setdefault(pipe, []).append(
                    {"run": run, "case_id": rec["case_id"], "metrics": m.to_dict(), "drops": [d.to_dict() for d in drops],
                     "final": final.model_dump()}
                )
    if args.out:
        Path(args.out).write_text(json.dumps(out))


if __name__ == "__main__":
    main()
