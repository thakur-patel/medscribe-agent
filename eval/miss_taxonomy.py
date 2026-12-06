"""Sort every medication miss in saved eval runs into a cause. No model calls.

    uv run python -m eval.miss_taxonomy --runs [label=]eval/results/<run> [...] --out <dir>

Reads saved runs (cases.jsonl) and the dev golden cases. Writes:
- misses.jsonl: one row per missed medication attribute per run.
- counts.json and counts.md: counts by category and run, by attribute, and the loss of C1 and C2
  compared with their own raw model output (what the validators removed).

A "miss" is a gold medication whose final value differs from the gold value under checker v2
(the default), plus a filled value where the gold is empty. Categories:

  not_in_transcript      gold value is not said in the transcript
  said_model_missed      said by the doctor, model left it empty
  said_model_wrong       said by the doctor, model gave a different value
  dropped_by_postcheck   model was right, the post-check blanked it (evidence or speaker rule)
  dropped_by_validator   model was right, grounding or a validator blanked it (C1 and C2)
  matcher_too_strict     same fact in other words or another slot (checker v3 accepts it)
  gold_questionable      hand-sorted: gold looks wrong or ambiguous (from the review file)
  gold_empty_model_filled  gold is empty, the model filled it (not in the task's list; see doc)
  changed_by_repair      the repair loop set a value that is wrong (c2_repair runs only)
  needs_review           code cannot decide; sorted by hand in the review file
  other                  with a reason

Code decides what it can. Anything else is `needs_review`. Hand decisions live in
eval/miss_taxonomy_review.json, keyed by case|medicine|attribute, so the result is reproducible.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from eval.cases import load_cases
from eval.checker_v3 import (
    attr_matches_v3,
    config_of,
    count_codes,
    med_view,
    name_match,
    numbers,
    tokens,
    v3_text,
)
from eval.checkers import EXACT_MED_ATTRS, normalize, values_match
from eval.repair_report import summarize_repairs
from medscribe.config import REPO_ROOT
from medscribe.schemas import MEDICATION_ATTRS, Prescription, Transcript

CATEGORIES = (
    "not_in_transcript",
    "said_model_missed",
    "said_model_wrong",
    "dropped_by_postcheck",
    "dropped_by_validator",
    "matcher_too_strict",
    "gold_questionable",
    "gold_empty_model_filled",
    "changed_by_repair",
    "needs_review",
    "other",
)
REPAIRABLE = ("strength", "dose", "frequency", "duration", "route")
REVIEW_FILE = REPO_ROOT / "eval/miss_taxonomy_review.json"

# Drop reason -> component that removed the value.
_POST_CHECK = ("no evidence cited", "unknown evidence ids", "cites non-doctor lines")
_GROUNDING = (
    "quote is not an exact excerpt",
    "quote is not present in the cited evidence",
    "value contains a number absent from its quote",
    "value and quote disagree about negation",
    "quote does not contain enough of the extracted value",
)


def drop_component(reason: str) -> str:
    if reason.startswith(_POST_CHECK[:2]):
        return "post_check"
    if reason.startswith(_POST_CHECK[2]):
        return "speaker_rule"
    if reason.startswith(_GROUNDING):
        return "grounding"
    if reason.startswith("numeric quantity"):
        return "numeric_validator"
    if reason.startswith("no exact or sufficiently similar medication"):
        return "medication_entity_check"
    return "field_validator"


# ---------------------------------------------------------------- helpers


def strict_equal(attr: str, a: str | None, b: str | None) -> bool:
    """The v2 rule for one medication attribute (instructions are fuzzy, the rest exact)."""
    if a is None or b is None:
        return a is None and b is None
    na, nb = normalize(a, attr), normalize(b, attr)
    return values_match(nb, na, True) if attr == "instructions" else na == nb


def said_in(
    attr: str, value: str | None, transcript: Transcript, line_ids: list[str] | None = None
) -> bool | None:
    """Is this value stated in the doctor's lines? Words, numbers and counts must all be found.

    With `line_ids` only those lines (if doctor lines) are searched, else all doctor lines.
    Returns True or False. A False can be a paraphrase the code cannot read, so callers treat
    "not said" together with a model value that was said as `needs_review`.
    """
    if value is None:
        return None
    chosen = [ln for ln in transcript.lines if ln.speaker == "doctor"]
    if line_ids:  # a gold value is checked against the lines the gold itself cites
        chosen = [ln for ln in transcript.lines if ln.id in line_ids and ln.speaker == "doctor"]
    text = v3_text(" ".join(ln.text for ln in chosen))
    v = v3_text(value)
    if not tokens(v) <= tokens(text):
        return False
    if not numbers(v) <= numbers(text):
        return False
    return count_codes(v) <= count_codes(text)


def load_review(path: Path | None = None) -> dict:
    path = path or REVIEW_FILE
    return json.loads(path.read_text()) if path.exists() else {}


def _sub_for_match(attr: str, g: dict, f: dict) -> str:
    gv, fv = g[attr], f[attr]
    if attr == "medicine_name":
        return "form_word_in_name"
    if re.search(r"\b(din|raat|subah|hafte|dino|ek|teen|paanch|baar|khali)\b", (fv or "").lower()):
        return "language"
    if gv is not None and fv is not None and tokens(v3_text(gv)) <= tokens(v3_text(fv)):
        return "extra_words"
    return "slot_boundary"


def _med_exact_v2(expected_views: list[dict], final: Prescription | None) -> list[bool]:
    """Same rule as eval.checkers.score_case: match by normalised final name, five exact attrs."""
    pred = {}
    for m in final.medications if final else []:
        if m.medicine_name.value is not None:
            v = med_view(m)
            pred[normalize(m.medicine_name.value)] = v
    out = []
    for g in expected_views:
        p = pred.get(normalize(g["medicine_name"]))
        out.append(
            p is not None
            and all(
                strict_equal(a, g[a], p[a]) if a != "instructions" else True
                for a in EXACT_MED_ATTRS
            )
        )
    return out


def _align(gold_views: list[dict], raw_views: list[dict]) -> list[tuple[int | None, bool]]:
    """For each gold medicine, (index in the model output, exact name?). Exact names first."""
    used: set[int] = set()
    result: list[tuple[int | None, bool]] = [(None, False)] * len(gold_views)
    for gi, g in enumerate(gold_views):
        for i, r in enumerate(raw_views):
            if (
                i not in used
                and r["medicine_name"]
                and (normalize(r["medicine_name"]) == normalize(g["medicine_name"]))
            ):
                used.add(i)
                result[gi] = (i, True)
                break
    for gi, g in enumerate(gold_views):
        if result[gi][0] is not None:
            continue
        for i, r in enumerate(raw_views):
            if (
                i not in used
                and r["medicine_name"]
                and name_match(g["medicine_name"], r["medicine_name"])
            ):
                used.add(i)
                result[gi] = (i, False)
                break
    return result


def _line_text(transcript: Transcript, ids: list[str]) -> str:
    by_id = transcript.by_id()
    return " | ".join(f"{i}: {by_id[i].text}" for i in ids if i in by_id)


# ---------------------------------------------------------------- one case


def analyse_case(
    run: str,
    pipeline: str,
    rec: dict,
    case,
    review: dict,
) -> tuple[list[dict], dict]:
    """Return (miss rows, med-level info) for one case of one run."""
    tr = case.transcript
    gold_meds = [m for m in case.expected.medications if m.medicine_name.value is not None]
    gviews = [med_view(m) for m in gold_meds]
    final = Prescription.model_validate(rec["prescription"]) if rec["prescription"] else None
    raw = Prescription.model_validate(rec["raw_prescription"]) if rec["raw_prescription"] else None
    fviews = [med_view(m) for m in (final.medications if final else [])]
    rviews = [med_view(m) for m in (raw.medications if raw else [])]
    drops = {d["path"]: d for d in rec.get("drops", [])}
    repairs = defaultdict(list)
    for r in (rec.get("repair") or {}).get("records", []):
        repairs[r["path"]].append(r)
    align = _align(gviews, rviews if rviews else fviews)
    exact_final = _med_exact_v2(gviews, final)
    exact_raw = _med_exact_v2(gviews, raw)
    matched_pred = {i for i, _ in align if i is not None}
    unmatched_pred = [i for i in range(len(rviews)) if i not in matched_pred]
    rows: list[dict] = []
    meds: list[dict] = []

    def emit(gi: int, attr: str, g, r, f, category: str, component: str | None, sub: str, pi):
        key = f"{case.case_id}|{normalize(gviews[gi]['medicine_name'])}|{attr}"
        note = None
        ov = review.get(key)
        if ov and category in ov.get("from", []):
            category, note = ov["category"], ov.get("note")
        ids = list(getattr(gold_meds[gi], attr).evidence) or list(
            gold_meds[gi].medicine_name.evidence
        )
        rows.append(
            {
                "case_id": case.case_id,
                "run": run,
                "pipeline": pipeline,
                "medicine": gviews[gi]["medicine_name"],
                "attribute": attr,
                "in_exact_recall": attr in EXACT_MED_ATTRS,
                "gold": g,
                "raw": r,
                "predicted": f,
                "category": category,
                "component": component,
                "sub": sub,
                "gold_lines": ids,
                "transcript_lines": _line_text(tr, ids),
                "review_key": key,
                "review_note": note,
            }
        )

    for gi, g in enumerate(gviews):
        pi, exact_name = align[gi]
        failing: list[str] = []
        first_row = len(rows)
        if pi is None:
            said = said_in("medicine_name", g["medicine_name"], tr)
            if said and unmatched_pred:
                cat, sub = "needs_review", "name_differs_from_model_name"
            else:
                cat, sub = ("said_model_missed" if said else "not_in_transcript"), "medicine_absent"
            names = [rviews[i]["medicine_name"] for i in unmatched_pred]
            emit(gi, "medicine_name", g["medicine_name"], None, names or None, cat, None, sub, None)
            meds.append(
                {
                    "exact_final": False,
                    "exact_raw": False,
                    "attrs": ["medicine_name"],
                    "categories": sorted({x["category"] for x in rows[first_row:]}),
                }
            )
            continue
        r = rviews[pi] if pi < len(rviews) else {a: None for a in MEDICATION_ATTRS}
        f = fviews[pi] if pi < len(fviews) else {a: None for a in MEDICATION_ATTRS}
        for attr in MEDICATION_ATTRS:
            G, R, F = g[attr], r[attr], f[attr]
            ok = strict_equal(attr, G, F)
            if ok:
                continue
            path = f"medications[{pi}].{attr}"
            if attr in EXACT_MED_ATTRS:
                failing.append(attr)
            comp = None
            sub = ""
            # 1. gold empty, model filled
            if G is None:
                if attr_matches_v3(attr, g, f):
                    cat, sub = "matcher_too_strict", _sub_for_match(attr, g, f)
                else:
                    cat = "gold_empty_model_filled"
                    sub = (
                        "value_in_transcript" if said_in(attr, F, tr) else "value_not_in_transcript"
                    )
                    if path in repairs and any(x["status"] == "applied" for x in repairs[path]):
                        cat, comp = "changed_by_repair", "repair"
                emit(gi, attr, G, R, F, cat, comp, sub, pi)
                continue
            # 2. same fact in other words or another slot
            if attr_matches_v3(attr, g, f):
                emit(gi, attr, G, R, F, "matcher_too_strict", None, _sub_for_match(attr, g, f), pi)
                continue
            # 3. model had it right, something removed it
            raw_right = strict_equal(attr, G, R) or attr_matches_v3(attr, g, r)
            if raw_right and F is None and path in drops:
                comp = drop_component(drops[path]["reason"])
                if not said_in(attr, G, tr, list(getattr(gold_meds[gi], attr).evidence)):
                    # The model copied a gold value that the doctor never said; dropping it is
                    # the designed behaviour, so the cause is the gold, not the validator.
                    emit(
                        gi,
                        attr,
                        G,
                        R,
                        F,
                        "not_in_transcript",
                        comp,
                        f"dropped as designed: {drops[path]['reason']}",
                        pi,
                    )
                    continue
                cat = (
                    "dropped_by_postcheck"
                    if comp in ("post_check", "speaker_rule")
                    else "dropped_by_validator"
                )
                emit(gi, attr, G, R, F, cat, comp, drops[path]["reason"], pi)
                continue
            if raw_right and path in drops and path in repairs:
                emit(
                    gi, attr, G, R, F, "changed_by_repair", "repair",
                    "a correct value was dropped, then the repair loop wrote a different one", pi,
                )  # fmt: skip
                continue
            if raw_right:
                # The neighbouring slot (dose, frequency, route, instructions) that carried part
                # of the fact may have been dropped, so the pooled comparison no longer matches.
                mates = [p for p in drops if p.startswith(f"medications[{pi}].") and p != path]
                if mates:
                    d = drops[mates[0]]
                    comp = drop_component(d["reason"])
                    cat = (
                        "dropped_by_postcheck"
                        if comp in ("post_check", "speaker_rule")
                        else "dropped_by_validator"
                    )
                    emit(
                        gi,
                        attr,
                        G,
                        R,
                        F,
                        cat,
                        comp,
                        f"neighbour {mates[0]} dropped: {d['reason']}",
                        pi,
                    )
                else:
                    emit(
                        gi,
                        attr,
                        G,
                        R,
                        F,
                        "other",
                        None,
                        "final differs from raw, no drop recorded",
                        pi,
                    )
                continue
            # 4. model was wrong or empty
            said_g = said_in(attr, G, tr, list(getattr(gold_meds[gi], attr).evidence))
            if R is None:
                if F is not None:
                    cat, comp, sub = "changed_by_repair", "repair", "repair filled a wrong value"
                else:
                    cat = "said_model_missed" if said_g else "not_in_transcript"
                    if path in repairs:
                        sub = "repair tried: " + ",".join(x["status"] for x in repairs[path])
            else:
                said_r = said_in(attr, R, tr)
                if said_g:
                    cat = "said_model_wrong"
                elif said_r:
                    cat, sub = "needs_review", "gold not found in transcript, model value is"
                else:
                    cat = "not_in_transcript"
                if F is None and path in drops:
                    sub = (sub + "; " if sub else "") + "wrong value was also dropped"
            emit(gi, attr, G, R, F, cat, comp, sub, pi)
        meds.append(
            {
                "exact_final": exact_final[gi],
                "exact_raw": exact_raw[gi],
                "attrs": failing,
                "medicine": g["medicine_name"],
                "case_id": case.case_id,
                "dropped": [
                    [p.split(".")[-1], drop_component(d["reason"]), d["reason"]]
                    for p, d in drops.items()
                    if p.startswith(f"medications[{pi}].")
                ],
                "categories": sorted(
                    {x["category"] for x in rows[first_row:] if x["in_exact_recall"]}
                ),
            }
        )
    return rows, {"meds": meds, "extra_pred": len(unmatched_pred)}


# ---------------------------------------------------------------- whole runs


def analyse_run(
    run_dir: Path, cases: dict, review: dict, golden_dir: Path, label: str | None = None
) -> dict:
    summary = json.loads((run_dir / "summary.json").read_text())
    rows: list[dict] = []
    meds: list[dict] = []
    for line in (run_dir / "cases.jsonl").read_text().splitlines():
        rec = json.loads(line)
        r, m = analyse_case(run_dir.name, summary["pipeline"], rec, cases[rec["case_id"]], review)
        for x in r:
            x["config"] = label or _config(run_dir.name, summary)
        for x in m["meds"]:
            x["case_id"], x["drop_components"] = (
                rec["case_id"],
                sorted(
                    {
                        drop_component(d["reason"])
                        for d in rec.get("drops", [])
                        if d["path"].startswith("medications[")
                    }
                ),
            )
        rows += r
        meds += m["meds"]
    exact = sum(x["exact_final"] for x in meds)
    repair = None
    if summary.get("repair_loop"):
        statuses: Counter = Counter()
        for line in (run_dir / "cases.jsonl").read_text().splitlines():
            for r in (json.loads(line).get("repair") or {}).get("records", []):
                statuses[r["status"]] += 1
        repair = {**summarize_repairs(run_dir, str(golden_dir)), "statuses": dict(statuses)}
        repair.pop("wrong_details", None)
    return {
        "repair": repair,
        "run": run_dir.name,
        "config": label or _config(run_dir.name, summary),
        "summary_med_exact_recall": summary["med_exact_recall"],
        "my_med_exact": exact,
        "my_med_expected": len(meds),
        "my_med_exact_recall": round(exact / len(meds), 4),
        "raw_med_exact": sum(x["exact_raw"] for x in meds),
        "rows": rows,
        "meds": meds,
    }


def _config(name: str, summary: dict) -> str:
    return config_of(name, summary["pipeline"])


def build_counts(results: list[dict]) -> dict:
    out: dict = {"by_run": {}, "by_config": {}, "by_attr": {}, "loss": {}, "check": []}
    for res in results:
        cnt = Counter(r["category"] for r in res["rows"])
        out["by_run"][res["run"]] = {"config": res["config"], "rows": len(res["rows"]), **cnt}
        out["check"].append(
            {
                "run": res["run"],
                "summary_med_exact_recall": res["summary_med_exact_recall"],
                "recomputed": res["my_med_exact_recall"],
                "agree": abs(res["summary_med_exact_recall"] - res["my_med_exact_recall"]) < 1e-4,
            }
        )
    by_cfg: dict[str, list[dict]] = defaultdict(list)
    for res in results:
        by_cfg[res["config"]].append(res)
    for cfg, rs in by_cfg.items():
        n = len(rs)
        cats = Counter()
        attrs: dict[str, Counter] = defaultdict(Counter)
        for res in rs:
            for r in res["rows"]:
                cats[r["category"]] += 1
                attrs[r["attribute"]][r["category"]] += 1
        out["by_config"][cfg] = {
            "runs": n,
            "mean_rows_per_run": round(sum(cats.values()) / n, 1),
            "mean_per_run": {k: round(v / n, 1) for k, v in sorted(cats.items())},
        }
        med_cats = Counter()
        for res in rs:
            for m in res["meds"]:
                if not m["exact_final"]:
                    for c in m["categories"] or ["none_found"]:
                        med_cats[c] += 1
        out.setdefault("meds_not_exact", {})[cfg] = {
            "mean_gold_meds_not_exact": round(
                sum(not m["exact_final"] for res in rs for m in res["meds"]) / n, 1
            ),
            "mean_per_run_by_category": {k: round(v / n, 1) for k, v in sorted(med_cats.items())},
        }
        if rs[0]["repair"] is not None:
            rows_all = [r for res in rs for r in res["rows"]]
            rep_rows = [r for r in rows_all if r["attribute"] in REPAIRABLE]
            blank = [r for r in rep_rows if r["predicted"] is None and r["gold"] is not None]
            out.setdefault("repair", {})[cfg] = {
                "per_run": {res["run"]: res["repair"] for res in rs},
                "mean_misses_in_repairable_attrs": round(len(rep_rows) / n, 1),
                "mean_blank_in_repairable_attrs": round(len(blank) / n, 1),
                "mean_blank_by_category": {
                    k: round(v / n, 1)
                    for k, v in sorted(Counter(r["category"] for r in blank).items())
                },
                "mean_misses_in_not_repairable_attrs": round(
                    sum(r["attribute"] not in REPAIRABLE for r in rows_all) / n, 1
                ),
            }
        out["by_attr"][cfg] = {
            a: {k: round(v / n, 1) for k, v in sorted(c.items())} for a, c in attrs.items()
        }
        # Loss: gold medicines exact in the raw model output but not in the final output.
        lost = Counter()
        lost_meds = 0
        for res in rs:
            for m in res["meds"]:
                if m["exact_raw"] and not m["exact_final"]:
                    lost_meds += 1
                    for c in m["drop_components"] or ["none_recorded"]:
                        lost[c] += 1
        lost_cases: dict[str, dict] = {}
        for res in rs:
            for m in res["meds"]:
                if m["exact_raw"] and not m["exact_final"]:
                    key = f"{m['case_id']}|{m.get('medicine')}"
                    e = lost_cases.setdefault(key, {"runs_lost": 0, "drops": set()})
                    e["runs_lost"] += 1
                    for a, comp, reason in m.get("dropped", []):
                        e["drops"].add(f"{a}: {comp}: {reason}")
        out.setdefault("lost_cases", {})[cfg] = {
            k: {"runs_lost": v["runs_lost"], "of_runs": n, "drops": sorted(v["drops"])}
            for k, v in sorted(lost_cases.items())
        }
        out["loss"][cfg] = {
            "mean_gold_meds": round(sum(len(r["meds"]) for r in rs) / n, 1),
            "mean_raw_exact": round(sum(r["raw_med_exact"] for r in rs) / n, 1),
            "mean_final_exact": round(sum(r["my_med_exact"] for r in rs) / n, 1),
            "mean_lost_after_model": round(lost_meds / n, 1),
            "components_of_lost_meds_mean_per_run": {k: round(v / n, 1) for k, v in lost.items()},
        }
    return out


def to_markdown(counts: dict) -> str:
    lines = ["# Miss taxonomy counts (synthetic, agent-drafted dev cases)", ""]
    lines += ["## Reproduction check (recomputed vs the run's summary.json)", ""]
    lines += ["| run | summary med exact recall | recomputed | agree |", "|---|---|---|---|"]
    for c in counts["check"]:
        lines.append(
            f"| {c['run']} | {c['summary_med_exact_recall']} | {c['recomputed']} | {c['agree']} |"
        )
    lines += ["", "## Misses per run, by category (attribute rows)", ""]
    cats = [c for c in CATEGORIES if any(c in v for v in counts["by_run"].values())]
    lines += ["| run | config | rows | " + " | ".join(cats) + " |"]
    lines += ["|---|---|---|" + "---|" * len(cats)]
    for run, v in counts["by_run"].items():
        lines.append(
            f"| {run} | {v['config']} | {v['rows']} | "
            + " | ".join(str(v.get(c, 0)) for c in cats)
            + " |"
        )
    lines += ["", "## Mean per run, by config", ""]
    lines += [
        "| config | runs | rows | " + " | ".join(cats) + " |",
        "|---|---|---|" + "---|" * len(cats),
    ]
    for cfg, v in counts["by_config"].items():
        lines.append(
            f"| {cfg} | {v['runs']} | {v['mean_rows_per_run']} | "
            + " | ".join(str(v["mean_per_run"].get(c, 0)) for c in cats)
            + " |"
        )
    lines += ["", "## Gold medicines exact in raw vs final output (mean per run)", ""]
    lines += [
        "| config | gold meds | exact in raw | exact in final | lost later | components |",
        "|---|---|---|---|---|---|",
    ]
    for cfg, v in counts["loss"].items():
        lines.append(
            f"| {cfg} | {v['mean_gold_meds']} | {v['mean_raw_exact']} | {v['mean_final_exact']} | "
            f"{v['mean_lost_after_model']} | {v['components_of_lost_meds_mean_per_run']} |"
        )
    lines += ["", "## Gold medicines that are not exact (v2), by cause (mean per run)", ""]
    lines += [
        "A medicine can have several causes, so the parts can add up to more than the total.",
        "",
    ]
    for cfg, v in counts["meds_not_exact"].items():
        lines.append(
            f"- {cfg}: not exact {v['mean_gold_meds_not_exact']}; {v['mean_per_run_by_category']}"
        )
    lines += ["", "## Medicines exact in the raw output but lost afterwards (by case)", ""]
    for cfg, per in counts["lost_cases"].items():
        lines.append(f"**{cfg}**")
        for k, v in per.items():
            lines.append(
                f"- {k}: lost in {v['runs_lost']} of {v['of_runs']} runs; drops: {v['drops']}"
            )
        lines.append("")
    if "repair" in counts:
        lines += ["", "## Repair loop", ""]
        for cfg, v in counts["repair"].items():
            lines.append(f"**{cfg}**: {json.dumps({k: x for k, x in v.items() if k != 'per_run'})}")
            for run, rr in v["per_run"].items():
                lines.append(f"- {run}: {json.dumps(rr)}")
    lines += ["", "## Mean misses per run by attribute and category", ""]
    for cfg, per_attr in counts["by_attr"].items():
        lines.append(f"**{cfg}**")
        for a in MEDICATION_ATTRS:
            if a in per_attr:
                lines.append(f"- {a}: {per_attr[a]}")
        lines.append("")
    return "\n".join(lines) + "\n"


def resolve(run: str) -> Path:
    p = Path(run)
    if not p.exists():
        p = REPO_ROOT / "eval/results" / run
    if not (p / "cases.jsonl").exists():
        raise SystemExit(
            f"{p}: cases.jsonl not found. Only summary.json is committed under docs/evidence; "
            "copy the full run folder into eval/results first."
        )
    return p


def main() -> None:
    parser = argparse.ArgumentParser(description="Sort medication misses in saved runs.")
    parser.add_argument("--runs", nargs="+", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--golden", default=str(REPO_ROOT / "eval/golden"))
    parser.add_argument("--review", default=str(REVIEW_FILE))
    args = parser.parse_args()
    cases = {c.case_id: c for c in load_cases(args.golden, "dev")}
    review = load_review(Path(args.review))
    results = []
    for item in args.runs:  # "folder" or "label=folder" (to tell repair v1 from v2 apart)
        label, _, folder = item.rpartition("=")
        results.append(
            analyse_run(resolve(folder), cases, review, Path(args.golden), label or None)
        )
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "misses.jsonl").open("w") as fh:
        for res in results:
            for row in res["rows"]:
                fh.write(json.dumps(row) + "\n")
    counts = build_counts(results)
    (out / "counts.json").write_text(json.dumps(counts, indent=2) + "\n")
    (out / "counts.md").write_text(to_markdown(counts))
    print(to_markdown(counts))


if __name__ == "__main__":
    main()
