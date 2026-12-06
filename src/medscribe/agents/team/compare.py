"""Build the E1 tables from saved run folders. No model calls.

    uv run python -m medscribe.agents.team.compare \
        c0=eval/results/<c0-run> single=eval/results/<single-run> team=eval/results/<team-run>

Prints three markdown tables: the headline table (checker v2 and experimental v3, cost,
latency, errors, spread over repeats), a per-section table, and trajectory checks.
A run folder is what `eval.run` writes: summary.json and cases.jsonl.
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any

from eval.cases import load_cases
from eval.checker_v3 import med_exact_v3
from eval.checkers import score_case
from medscribe.agents.team.roles import SECTIONS
from medscribe.config import REPO_ROOT
from medscribe.schemas import Prescription

GROUPS = {
    "intake sections": SECTIONS["intake_specialist"],
    "medications": SECTIONS["medication_specialist"],
    "diagnosis, investigations, advice, follow-up": SECTIONS["diagnosis_advice_specialist"],
}
_SCALAR_OR_LIST = (
    "chief_complaints",
    "history_of_present_illness",
    "duration",
    "associated_symptoms",
    "past_medical_history",
    "family_history",
    "personal_history",
    "medication_history",
    "allergies",
    "examination_findings",
    "diagnosis",
    "medications",
    "investigations",
    "advice",
    "follow_up",
    "patient_details",
)


def project(rx: Prescription | None, sections: tuple[str, ...]) -> Prescription | None:
    """Keep only `sections`; every other section is reset to empty."""
    if rx is None:
        return None
    blank = Prescription()
    drop = {s: getattr(blank, s) for s in _SCALAR_OR_LIST if s not in sections}
    return rx.model_copy(update=drop, deep=True)


def _rx(data: dict | None) -> Prescription | None:
    return Prescription.model_validate(data) if data else None


def load_run(folder: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    summary = json.loads((folder / "summary.json").read_text())
    records = [json.loads(x) for x in (folder / "cases.jsonl").read_text().splitlines() if x]
    return summary, records


def _spread(values: list[float], digits: int = 3) -> str:
    if not values:
        return "n/a"
    mean = statistics.fmean(values)
    if len(values) == 1:
        return f"{mean:.{digits}f}"
    return f"{mean:.{digits}f} ({min(values):.{digits}f} to {max(values):.{digits}f})"


def analyse(folder: Path) -> dict[str, Any]:
    summary, records = load_run(folder)
    cases = {c.case_id: c for c in load_cases(REPO_ROOT / "eval/golden", summary["split"])}
    repeats = sorted({r.get("repeat", 1) for r in records})
    per_repeat: list[dict[str, Any]] = []
    for rep in repeats:
        rows = [r for r in records if r.get("repeat", 1) == rep]
        v3 = [med_exact_v3(cases[r["case_id"]].expected, _rx(r["prescription"])) for r in rows]
        sections: dict[str, dict[str, int]] = {}
        for name, secs in GROUPS.items():
            tp = pred = exp = med_ok = med_n = 0
            for r in rows:
                case = cases[r["case_id"]]
                m = score_case(
                    project(case.expected, secs),
                    project(_rx(r["prescription"]), secs),
                    project(_rx(r["raw_prescription"]), secs),
                    case.transcript,
                )
                tp, pred, exp = tp + m.field_tp, pred + m.field_pred, exp + m.field_expected
                med_ok, med_n = med_ok + m.med_exact, med_n + m.med_expected
            sections[name] = {"tp": tp, "pred": pred, "exp": exp, "med_ok": med_ok, "med_n": med_n}
        per_repeat.append(
            {
                "v3_ok": sum(a for a, _ in v3),
                "v3_n": sum(b for _, b in v3),
                "v2_ok": sum(r["metrics"]["med_exact"] for r in rows),
                "v2_n": sum(r["metrics"]["med_expected"] for r in rows),
                "failed": sum(not r["ok"] for r in rows),
                "invented_raw": sum(r["metrics"]["raw_invented"] for r in rows),
                "invented_final": sum(r["metrics"]["final_invented"] for r in rows),
                "sections": sections,
            }
        )
    return {"summary": summary, "per_repeat": per_repeat, "records": records}


def _ratio(num: int, den: int) -> float:
    return num / den if den else 0.0


def headline_row(label: str, a: dict[str, Any]) -> str:
    s, reps = a["summary"], a["per_repeat"]
    stats = s.get("repeat_stats", {})

    def cell(key: str) -> str:
        if key in stats:
            return f"{stats[key]['mean']:.3f} ({stats[key]['min']:.3f} to {stats[key]['max']:.3f})"
        return f"{s[key]:.3f}"

    ag = s.get("agent") or {}
    return (
        f"| {label} | {s['pipeline']} | {s['model']} | {s['cases']} x {len(reps)} | "
        f"{cell('field_precision')} | {cell('field_recall')} | "
        f"{_spread([_ratio(r['v2_ok'], r['v2_n']) for r in reps])} | "
        f"{_spread([_ratio(r['v3_ok'], r['v3_n']) for r in reps])} | "
        f"{sum(r['invented_raw'] + r['invented_final'] for r in reps)} | "
        f"{s['cost_usd_per_case']:.5f} | {s['latency_s_median']:.1f} / {s['latency_s_p95']:.1f} | "
        f"{sum(r['failed'] for r in reps)} | "
        f"{ag.get('llm_calls_per_case_mean', 1)} / {ag.get('tool_calls_per_case_mean', 0)} |"
    )


def tables(runs: dict[str, dict[str, Any]]) -> str:
    out = [
        "### Headline (synthetic, agent-drafted dev cases; v3 is experimental)",
        "",
        "| config | pipeline | model | cases x repeats | field P | field R | med exact v2 | "
        "med exact v3 | invented | cost USD/case | latency s med / p95 | failed | "
        "LLM / tool calls per case |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    out += [headline_row(label, a) for label, a in runs.items()]
    out += [
        "",
        "### Per section (field precision / recall pooled over cases; "
        "medication exact v2; mean over repeats)",
        "",
        "| config | " + " | ".join(GROUPS) + " |",
        "|---|" + "---|" * len(GROUPS),
    ]
    for label, a in runs.items():
        cells = []
        for name in GROUPS:
            p = statistics.fmean(
                _ratio(r["sections"][name]["tp"], r["sections"][name]["pred"])
                for r in a["per_repeat"]
            )
            rc = statistics.fmean(
                _ratio(r["sections"][name]["tp"], r["sections"][name]["exp"])
                for r in a["per_repeat"]
            )
            extra = ""
            if name == "medications":
                m = statistics.fmean(
                    _ratio(r["sections"][name]["med_ok"], r["sections"][name]["med_n"])
                    for r in a["per_repeat"]
                )
                extra = f", exact {m:.3f}"
            cells.append(f"P {p:.3f} / R {rc:.3f}{extra}")
        out.append(f"| {label} | " + " | ".join(cells) + " |")
    out += [
        "",
        "### Trajectory checks (agent runs only)",
        "",
        "| config | runs | ended by finish | budget runs out | repeated calls (runs) | "
        "denied calls | rejected proposals per case | replan triggers | runs replanned |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for label, a in runs.items():
        ag = a["summary"].get("agent")
        if not ag:
            continue
        ended = ag.get("agent_ended_by", {})
        total = sum(ended.values()) or 1
        out.append(
            f"| {label} | {ag['runs']} | {ended.get('finish', 0)} of {total} agent loops | "
            f"{ag['budget_exhausted_runs']} | {ag['duplicate_calls_total']} "
            f"({ag['runs_with_duplicate_call']}) | {ag['denied_calls_total']} | "
            f"{ag['proposals_rejected_per_case_mean']} | {ag['replan_triggers']} | "
            f"{ag['runs_with_replan']} |"
        )
    return "\n".join(out) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", help="label=folder")
    parser.add_argument("--out", type=Path, help="write the markdown here too")
    args = parser.parse_args()
    runs = {}
    for item in args.runs:
        label, _, folder = item.partition("=")
        runs[label] = analyse(Path(folder))
    text = tables(runs)
    print(text)
    if args.out:
        args.out.write_text(text)


if __name__ == "__main__":
    main()
