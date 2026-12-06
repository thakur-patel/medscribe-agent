"""Compare saved C0, C1, and C2 evaluation runs without rerunning models."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

METRICS = (
    "field_precision",
    "field_recall",
    "med_exact_recall",
    "invented_rate_raw",
    "invented_rate_final",
    "cost_usd_per_case",
    "combined_provider_cost_usd",
    "embedding_provider_cost_usd_per_case",
    "combined_provider_cost_usd_including_embeddings",
    "latency_s_median",
    "latency_s_p95",
)


SPREAD_METRICS = (
    "field_precision",
    "field_recall",
    "med_exact_recall",
    "missing_info_recall",
    "invented_rate_final",
)


def noise_check(a: dict[str, Any], b: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Is the gap between runs `a` and `b` bigger than the run-to-run spread?

    Spread is the larger of the two runs' (max - min) over their repeats. If the absolute
    difference of the means is larger than that spread, the verdict is "signal"; otherwise
    "noise". A run with one repeat has no spread, so the verdict is "no repeats" and the
    difference should not be trusted.
    """
    stats_a = a.get("repeat_stats") or {}
    stats_b = b.get("repeat_stats") or {}
    out: dict[str, dict[str, Any]] = {}
    for metric in SPREAD_METRICS:
        mean_a, mean_b = a.get(metric), b.get(metric)
        if not isinstance(mean_a, (int, float)) or not isinstance(mean_b, (int, float)):
            continue
        diff = round(mean_b - mean_a, 4)
        if metric not in stats_a or metric not in stats_b:
            out[metric] = {"difference": diff, "spread": None, "verdict": "no repeats"}
            continue
        spread = max(
            stats_a[metric]["max"] - stats_a[metric]["min"],
            stats_b[metric]["max"] - stats_b[metric]["min"],
        )
        verdict = "signal" if abs(diff) > spread else "noise"
        out[metric] = {"difference": diff, "spread": round(spread, 4), "verdict": verdict}
    return out


def _read_run(path: str | Path) -> tuple[dict[str, Any], set[str]]:
    run_dir = Path(path)
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    cases = {
        json.loads(line)["case_id"]
        for line in (run_dir / "cases.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    if not cases:
        raise ValueError(f"{run_dir} contains no case records")
    return summary, cases


def compare_runs(
    c0_path: str | Path,
    c1_path: str | Path,
    c2_path: str | Path,
    output_dir: str | Path | None = None,
) -> Path:
    runs = {
        "C0": _read_run(c0_path),
        "C1": _read_run(c1_path),
        "C2": _read_run(c2_path),
    }
    case_sets = {tuple(sorted(case_ids)) for _, case_ids in runs.values()}
    if len(case_sets) != 1:
        raise ValueError("C0, C1, and C2 must contain exactly the same case IDs")
    splits = {summary.get("split") for summary, _ in runs.values()}
    if len(splits) != 1:
        raise ValueError("C0, C1, and C2 must use the same evaluation split")

    metrics = {
        metric: {name: summary.get(metric) for name, (summary, _) in runs.items()}
        for metric in METRICS
    }
    c0 = runs["C0"][0]
    c1 = runs["C1"][0]
    c2 = runs["C2"][0]
    report = {
        "split": next(iter(splits)),
        "case_count": len(next(iter(case_sets))),
        "runs": {
            name: {
                "path": str(Path(path).resolve()),
                "timestamp": summary.get("timestamp"),
                "pipeline": summary.get("pipeline"),
            }
            for name, path in (
                ("C0", c0_path),
                ("C1", c1_path),
                ("C2", c2_path),
            )
            for summary, _ in (runs[name],)
        },
        "metrics": metrics,
        "signal_vs_noise": {
            "C1 vs C0": noise_check(c0, c1),
            "C2 vs C1": noise_check(c1, c2),
            "C2 vs C0": noise_check(c0, c2),
        },
        "c1_gates_vs_c0": {
            "field_precision_no_regression": _at_least(
                c1.get("field_precision"), c0.get("field_precision")
            ),
            "field_recall_no_regression": _at_least(c1.get("field_recall"), c0.get("field_recall")),
            "medication_exact_match_improved": _greater(
                c1.get("med_exact_recall"), c0.get("med_exact_recall")
            ),
            "invented_rate_not_increased": _at_most(
                c1.get("invented_rate_final"), c0.get("invented_rate_final")
            ),
            "raw_invented_rate_not_increased": _at_most(
                c1.get("invented_rate_raw"), c0.get("invented_rate_raw")
            ),
        },
        "c2_prescription_metrics_vs_c1": {
            "field_precision_no_regression": _at_least(
                c2.get("field_precision"), c1.get("field_precision")
            ),
            "field_recall_no_regression": _at_least(c2.get("field_recall"), c1.get("field_recall")),
            "medication_exact_match_no_regression": _at_least(
                c2.get("med_exact_recall"), c1.get("med_exact_recall")
            ),
            "invented_rate_not_increased": _at_most(
                c2.get("invented_rate_final"), c1.get("invented_rate_final")
            ),
            "raw_invented_rate_not_increased": _at_most(
                c2.get("invented_rate_raw"), c1.get("invented_rate_raw")
            ),
        },
        "c2_gates_vs_c0": {
            "field_precision_no_regression": _at_least(
                c2.get("field_precision"), c0.get("field_precision")
            ),
            "field_recall_no_regression": _at_least(c2.get("field_recall"), c0.get("field_recall")),
            "medication_exact_match_improved": _greater(
                c2.get("med_exact_recall"), c0.get("med_exact_recall")
            ),
            "final_invented_rate_not_increased": _at_most(
                c2.get("invented_rate_final"), c0.get("invented_rate_final")
            ),
            "raw_invented_rate_not_increased": _at_most(
                c2.get("invented_rate_raw"), c0.get("invented_rate_raw")
            ),
        },
    }

    destination = Path(output_dir) if output_dir else Path(c2_path)
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "comparison.json").write_text(
        json.dumps(report, indent=2) + "\n",
        encoding="utf-8",
    )
    (destination / "comparison.md").write_text(_to_markdown(report), encoding="utf-8")
    return destination


def _at_least(actual: object, baseline: object) -> bool | None:
    if not isinstance(actual, (float, int)) or not isinstance(baseline, (float, int)):
        return None
    return actual >= baseline


def _greater(actual: object, baseline: object) -> bool | None:
    if not isinstance(actual, (float, int)) or not isinstance(baseline, (float, int)):
        return None
    return actual > baseline


def _at_most(actual: object, baseline: object) -> bool | None:
    if not isinstance(actual, (float, int)) or not isinstance(baseline, (float, int)):
        return None
    return actual <= baseline


def _to_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# C0 / C1 / C2 comparison ({report['split']})",
        "",
        f"Cases compared: {report['case_count']}",
        "",
        "| Metric | C0 | C1 | C2 |",
        "|---|---:|---:|---:|",
    ]
    for metric, values in report["metrics"].items():
        lines.append(f"| {metric} | {values['C0']} | {values['C1']} | {values['C2']} |")
    lines.extend(["", "## Signal or noise (difference vs run-to-run spread)", ""])
    for pair, checks in report.get("signal_vs_noise", {}).items():
        lines.append(f"**{pair}**")
        lines.extend(
            f"- {m}: diff {c['difference']}, spread {c['spread']}, {c['verdict']}"
            for m, c in checks.items()
        )
        lines.append("")
    lines.extend(["", "## C1 gates against C0", ""])
    lines.extend(f"- {key}: {value}" for key, value in report["c1_gates_vs_c0"].items())
    lines.extend(["", "## C2 gates against C1", ""])
    lines.extend(
        f"- {key}: {value}" for key, value in report["c2_prescription_metrics_vs_c1"].items()
    )
    lines.extend(["", "## C2 gates against C0", ""])
    lines.extend(f"- {key}: {value}" for key, value in report["c2_gates_vs_c0"].items())
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare saved C0/C1/C2 result directories.")
    parser.add_argument("--c0", help="saved C0 eval result directory")
    parser.add_argument("--c1", help="saved C1 eval result directory")
    parser.add_argument("--c2", help="saved C2 eval result directory")
    parser.add_argument("--output", help="output directory; defaults to the C2 run directory")
    parser.add_argument(
        "--pair",
        nargs=2,
        metavar=("A", "B"),
        help="compare any two saved runs for signal vs noise (prints JSON)",
    )
    args = parser.parse_args()
    if args.pair:
        a, b = (json.loads((Path(p) / "summary.json").read_text()) for p in args.pair)
        print(json.dumps(noise_check(a, b), indent=2))
        return
    if not (args.c0 and args.c1 and args.c2):
        parser.error("give --c0 --c1 --c2, or --pair A B")
    destination = compare_runs(args.c0, args.c1, args.c2, args.output)
    print(f"Comparison written to {destination}")


if __name__ == "__main__":
    main()
