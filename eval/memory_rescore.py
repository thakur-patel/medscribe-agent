"""Apply a doctor's style rules to a saved eval run and re-score it. No model calls.

Usage:
  uv run python -m eval.memory_rescore eval/results/<run> frequency_style=abbreviation

Prints edits needed and the accuracy metrics before and after the rules are applied. Rules are
applied by code after extraction and validation, the same step the C2 graph uses.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from eval.cases import load_cases
from eval.checkers import CaseMetrics, aggregate, score_case
from medscribe.memory.style import StyleRule, apply_style, edits_needed
from medscribe.schemas import Prescription

KEYS = ("field_precision", "field_recall", "med_exact_recall", "invented_rate_final")


def rescore(run_dir: Path, rules: list[StyleRule], golden_dir: str = "eval/golden") -> dict:
    cases = {c.case_id: c for c in load_cases(golden_dir, "dev")}
    before, after = [], []
    edits_before = edits_after = 0
    for line in (run_dir / "cases.jsonl").read_text().splitlines():
        rec = json.loads(line)
        case = cases[rec["case_id"]]
        rx = Prescription.model_validate(rec["prescription"]) if rec["prescription"] else None
        raw = (
            Prescription.model_validate(rec["raw_prescription"])
            if rec["raw_prescription"]
            else None
        )
        before.append(CaseMetrics(**score_case(case.expected, rx, raw, case.transcript).to_dict()))
        styled = apply_style(rx, rules) if rx else None
        after.append(
            CaseMetrics(**score_case(case.expected, styled, raw, case.transcript).to_dict())
        )
        edits_before += edits_needed(rec["prescription"], rules)
        edits_after += edits_needed(styled.model_dump() if styled else None, rules)
    agg_b, agg_a = aggregate(before), aggregate(after)
    return {
        "run": run_dir.name,
        "rules": {r.kind: r.value for r in rules},
        "edits_needed_before": edits_before,
        "edits_needed_after": edits_after,
        "before": {k: agg_b[k] for k in KEYS if k in agg_b},
        "after": {k: agg_a[k] for k in KEYS if k in agg_a},
    }


if __name__ == "__main__":
    run = Path(sys.argv[1])
    pairs = dict(arg.split("=", 1) for arg in sys.argv[2:])
    rules = [
        StyleRule(f"r{i}", "eval", kind, value, "approved", "", "eval")
        for i, (kind, value) in enumerate(pairs.items())
    ]
    print(json.dumps(rescore(run, rules), indent=2))
