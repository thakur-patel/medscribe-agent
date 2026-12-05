"""Repeat statistics: mean, spread, and pass^k.

Model output varies from run to run. To trust a small difference between two systems we run each
three times (course Faculty 12: repeated trials, pass^k) and compare the gap with the spread.

Definition of a PASS for one case in one run (all must hold):
- the run did not fail (record["ok"] is true);
- every expected field was found (field_tp == field_expected);
- every expected medication matched exactly (med_exact == med_expected);
- every expected "not stated" field came back null and flagged
  (missing_recalled == missing_expected);
- nothing invented and no speaker violation, in the raw output and the final output.

pass^k is the share of cases that pass in ALL k runs. pass@1 (mean pass rate) is also reported.
pass^k is stricter: a case that passes 2 of 3 times counts for pass@1 but not for pass^3.
"""

from __future__ import annotations

import statistics
from typing import Any

# Metrics that get mean / std / min / max when a run is repeated.
STAT_METRICS = (
    "field_precision",
    "field_recall",
    "med_exact_recall",
    "missing_info_recall",
    "invented_rate_raw",
    "invented_rate_final",
    "speaker_violations_final",
    "cost_usd_per_case",
    "latency_s_median",
    "latency_s_p95",
    "failed_runs",
)


def case_passes(record: dict[str, Any]) -> bool:
    m = record["metrics"]
    return bool(
        record["ok"]
        and m["field_tp"] == m["field_expected"]
        and m["med_exact"] == m["med_expected"]
        and m["missing_recalled"] == m["missing_expected"]
        and m["raw_invented"] == 0
        and m["final_invented"] == 0
        and m["raw_speaker_violations"] == 0
        and m["final_speaker_violations"] == 0
    )


def pass_stats(runs: list[list[dict[str, Any]]]) -> dict[str, Any]:
    """`runs` is one list of case records per repeat, all over the same cases."""
    by_case: dict[str, list[bool]] = {}
    for records in runs:
        for record in records:
            by_case.setdefault(record["case_id"], []).append(case_passes(record))
    k = len(runs)
    n = len(by_case)
    all_pass = sorted(c for c, flags in by_case.items() if len(flags) == k and all(flags))
    pass_at_1 = [sum(flags) / len(flags) for flags in by_case.values()]
    return {
        "k": k,
        "cases": n,
        "pass_at_1_mean": round(sum(pass_at_1) / n, 4) if n else 0.0,
        "pass_hat_k": round(len(all_pass) / n, 4) if n else 0.0,
        "pass_hat_k_cases": all_pass,
        "flaky_cases": sorted(c for c, flags in by_case.items() if any(flags) and not all(flags)),
        "never_pass_cases": sorted(c for c, flags in by_case.items() if not any(flags)),
    }


def metric_stats(summaries: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for key in STAT_METRICS:
        values = [s[key] for s in summaries if isinstance(s.get(key), (int, float))]
        if not values:
            continue
        out[key] = {
            "mean": round(statistics.fmean(values), 4),
            "std": round(statistics.stdev(values), 4) if len(values) > 1 else 0.0,
            "min": round(min(values), 4),
            "max": round(max(values), 4),
        }
    return out


def combine(summaries: list[dict[str, Any]], runs: list[list[dict[str, Any]]]) -> dict[str, Any]:
    """Top-level numbers are the MEAN over repeats; details sit under repeat_stats and pass."""
    first = dict(summaries[0])
    stats = metric_stats(summaries)
    for key, value in stats.items():
        first[key] = value["mean"]
    cost_total = sum(s.get("cost_usd_total", 0.0) for s in summaries)
    first["cost_usd_total"] = round(cost_total, 6)
    first["repeats"] = len(summaries)
    first["repeat_stats"] = stats
    first["pass"] = pass_stats(runs)
    first["per_repeat"] = [
        {k: s.get(k) for k in ("field_precision", "field_recall", "med_exact_recall")}
        for s in summaries
    ]
    return first
