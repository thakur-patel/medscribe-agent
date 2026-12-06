"""Replay saved raw model outputs through the C1 validators. No model calls.

    PYTHONPATH=. uv run python docs/evidence/validator-fixes/replay_validators.py \
        --out /tmp/replay_after [--repro] [--compare /tmp/replay_before]

The model answer is read from `raw_prescription` in each saved case record and handed to the
real `draft_c1` through a fake LLM, so the post-check, grounding, numeric validator, field
validator and entity check all run as in C1. The semantic verifier is a model call, so it is
off: "before" and "after" are replayed the same way and can be compared fairly.

It writes one folder per saved run (same layout as eval/results) with the replayed
prescription and re-scored metrics. With --compare it lists every value that is present after
and absent before, with the gold value and a verdict (a value is "wrong" when neither checker
v2 nor checker v3 accepts it).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from eval.cases import load_cases
from eval.checker_v3 import attr_matches_v3, med_view, name_match
from eval.checkers import MEDICATION_ATTRS, normalize, score_case, values_match
from eval.run import summarize
from medscribe.llm import FakeLLM
from medscribe.pipeline.c1 import draft_c1
from medscribe.schemas import Prescription

REPO_ROOT = Path.cwd()  # run from the worktree root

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
META_KEYS = ("name", "split", "pipeline", "model", "prompt", "models_config_version", "timestamp")


def replay(case, record):
    raw = json.dumps(record["raw_prescription"])
    llm = FakeLLM([raw])
    result = draft_c1(case.transcript, llm, "{{TRANSCRIPT}}", semantic_verification=False)
    return result.prescription, result.drops


def run_all(out_dir: Path, repro: bool) -> None:
    cases = {c.case_id: c for c in load_cases(REPO_ROOT / "eval/golden", "dev")}
    for pipe, runs in RUNS.items():
        for run in runs:
            src = REPO_ROOT / "eval/results" / run
            old = json.loads((src / "summary.json").read_text())
            records = []
            for line in (src / "cases.jsonl").read_text().splitlines():
                rec = json.loads(line)
                case = cases[rec["case_id"]]
                final, drops = replay(case, rec)
                if repro and rec["case_id"] in REPRO and run == runs[0]:
                    for d in drops:
                        if d.path.rsplit(".", 1)[-1] in REPRO[rec["case_id"]]:
                            where = f"{pipe} {rec['case_id']} {d.path}"
                            print(f"{where} dropped {d.original_value!r}: {d.reason}")
                raw = Prescription.model_validate(rec["raw_prescription"])
                metrics = score_case(case.expected, final, raw, case.transcript)
                records.append(
                    {
                        **rec,
                        "prescription": final.model_dump(),
                        "drops": [d.to_dict() for d in drops],
                        "metrics": metrics.to_dict(),
                    }
                )
            meta = {k: old[k] for k in META_KEYS if k in old} | {"replayed_from": run}
            out = out_dir / run
            out.mkdir(parents=True, exist_ok=True)
            (out / "cases.jsonl").write_text("\n".join(json.dumps(r) for r in records) + "\n")
            (out / "summary.json").write_text(json.dumps(summarize(records, meta), indent=2) + "\n")


def _verdict(expected: Prescription, value: str, attr: str, med) -> tuple[str, str | None]:
    gold = next(
        (m for m in expected.medications if m.medicine_name.value
         and name_match(m.medicine_name.value, med.medicine_name.value)),
        None,
    )  # fmt: skip
    if gold is None:
        return "wrong", None
    gv = getattr(gold, attr).value
    if gv is not None and values_match(normalize(gv, attr), normalize(value, attr), True):
        return "ok", gv
    if attr_matches_v3(attr, med_view(gold), med_view(med)):
        return "ok", gv
    return "wrong", gv


def compare(before: Path, after: Path) -> list[dict]:
    cases = {c.case_id: c for c in load_cases(REPO_ROOT / "eval/golden", "dev")}
    rows = []
    for pipe, runs in RUNS.items():
        for run in runs:
            b = [json.loads(x) for x in (before / run / "cases.jsonl").read_text().splitlines()]
            a = [json.loads(x) for x in (after / run / "cases.jsonl").read_text().splitlines()]
            for rb, ra in zip(b, a, strict=True):
                pb = Prescription.model_validate(rb["prescription"])
                pa = Prescription.model_validate(ra["prescription"])
                for i, med in enumerate(pa.medications):
                    for attr in MEDICATION_ATTRS:
                        if attr == "medicine_name" or getattr(med, attr).value is None:
                            continue
                        was = (
                            getattr(pb.medications[i], attr).value
                            if i < len(pb.medications)
                            else None
                        )
                        if was is not None:
                            continue
                        value = str(getattr(med, attr).value)
                        expected = cases[ra["case_id"]].expected
                        verdict, gold = _verdict(expected, value, attr, med)
                        row = {"pipeline": pipe, "run": run, "case_id": ra["case_id"]}
                        row |= {"attr": attr, "value": value, "gold": gold, "verdict": verdict}
                        rows.append(row)
    return rows + compare_other_fields(before, after, cases)


def compare_other_fields(before: Path, after: Path, cases) -> list[dict]:
    """Same check for fields outside `medications` (for example the symptom duration)."""
    rows = []
    for pipe, runs in RUNS.items():
        for run in runs:
            b = [json.loads(x) for x in (before / run / "cases.jsonl").read_text().splitlines()]
            a = [json.loads(x) for x in (after / run / "cases.jsonl").read_text().splitlines()]
            for rb, ra in zip(b, a, strict=True):
                fb = dict(Prescription.model_validate(rb["prescription"]).iter_fields())
                gold = dict(cases[ra["case_id"]].expected.iter_fields())
                for path, field in Prescription.model_validate(ra["prescription"]).iter_fields():
                    if path.startswith("medications[") or field.value is None:
                        continue
                    if fb[path].value is not None:
                        continue
                    gv = gold[path].value if path in gold else None
                    ok = gv is not None and values_match(
                        normalize(gv), normalize(field.value), True
                    )
                    rows.append(
                        {
                            "pipeline": pipe,
                            "run": run,
                            "case_id": ra["case_id"],
                            "attr": path,
                            "value": str(field.value),
                            "gold": gv,
                            "verdict": "ok" if ok else "wrong",
                        }
                    )
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--repro", action="store_true")
    ap.add_argument("--compare", help="a folder written by an earlier replay (the 'before')")
    args = ap.parse_args()
    run_all(Path(args.out), args.repro)
    if args.compare:
        rows = compare(Path(args.compare), Path(args.out))
        (Path(args.out) / "newly_accepted.json").write_text(json.dumps(rows, indent=1))
        wrong = [r for r in rows if r["verdict"] == "wrong"]
        print(f"newly present values: {len(rows)}; judged wrong against gold: {len(wrong)}")
        for r in rows:
            print(r["pipeline"], r["run"][-8:], r["case_id"], r["attr"], repr(r["value"]),
                  "gold:", repr(r["gold"]), r["verdict"])  # fmt: skip


if __name__ == "__main__":
    main()
