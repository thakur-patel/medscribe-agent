"""Combine several single-run folders of the same config into mean, min and max per metric.

Usage: uv run python -m eval.aggregate_runs eval/results/<run1> eval/results/<run2> ...
Used when repeats were run as separate processes to finish faster.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

METRICS = (
    "field_precision",
    "field_recall",
    "med_exact_recall",
    "med_exact_precision",
    "invented_rate_final",
    "speaker_violations_final",
    "cost_usd_per_case",
    "latency_s_median",
    "latency_s_p95",
)


def aggregate(folders: list[Path]) -> dict:
    summaries = [json.loads((f / "summary.json").read_text()) for f in folders]
    out: dict = {"runs": [f.name for f in folders], "n": len(summaries)}
    for key in METRICS:
        values = [s[key] for s in summaries if s.get(key) is not None]
        if values:
            out[key] = {
                "mean": round(statistics.mean(values), 4),
                "min": min(values),
                "max": max(values),
                "values": values,
            }
    return out


if __name__ == "__main__":
    print(json.dumps(aggregate([Path(p) for p in sys.argv[1:]]), indent=2))
