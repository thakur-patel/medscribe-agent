"""Checker v3 (experimental, medication exact match only). Re-scores saved runs. v2 stays default.

    uv run python -m eval.checker_v3 [label=]eval/results/<run> [...] [--out table.json]

Why: reading the misses on the 48 dev cases (docs/iter/miss-analysis.md) showed that many
"misses" are the same fact written in other words or placed in a neighbouring slot
("Twice a day after food" vs frequency "Twice a day" plus instructions "After food").
v3 only changes how a medication is compared. Field precision and recall are not touched.

Rules that stay strict (same as v2):
- strength must match after normalising (units, spacing).
- numbers must be equal on both sides (dose, duration), and a count word such as
  twice or thrice must give the same count ("twice a day" never matches "three times a day").
- negation: a negation word on the gold side must be on the predicted side. v3 looks at the
  whole text; v2 only looks at the first word ("Do not take with milk" passes v2 against
  "Take with milk").
- a gold value that is empty and a predicted value that is filled still fails, unless the
  predicted words are all found in another slot of the gold medicine (same fact, other slot).

Rules that are looser than v2:
- medicine name: extra dosage-form words are ignored ("paracetamol syrup" = "paracetamol").
- dose and duration: extra words on the predicted side are allowed ("1 glass" = "one glass
  after every loose motion"). Hindi words din, raat, subah are read as day, night, morning,
  and ek, teen, paanch as 1, 3, 5.
- frequency: the gold words may be found anywhere in the predicted frequency, dose, route or
  instructions of the same medicine (slot boundary); "bd" and "twice a day" are the same count.

These rules were written after reading the dev misses, so the dev set is partly tuned on.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
from pathlib import Path

from eval.cases import load_cases
from eval.checkers import (
    EXACT_MED_ATTRS,
    NEGATION_WORDS,
    STOPWORDS,
    _stem,
    normalize,
    values_match,
)
from medscribe.config import REPO_ROOT
from medscribe.schemas import MEDICATION_ATTRS, Prescription

CHECKER_V3_VERSION = "v3-experimental"

FORM_WORDS = {
    "tablet", "tab", "capsule", "cap", "syrup", "cream", "ointment", "gel", "drop", "drops",
    "inhaler", "suspension", "solution", "injection", "cough", "nasal", "eye", "ear", "oral",
    "spray", "lotion", "powder", "sachet",
}  # fmt: skip
_HINDI = {"din": "day", "dino": "day", "hafte": "week", "raat": "night", "subah": "morning"}
_HINDI_NUMBERS = {
    "ek": "1", "teen": "3", "char": "4", "chaar": "4", "paanch": "5", "panch": "5",
    "chhe": "6", "saat": "7", "aath": "8", "nau": "9", "das": "10",
}  # fmt: skip
# Words that carry no fact for slot comparison ("Apply on the area" = "on the area").
_EXTRA_STOP = {
    "have", "has", "had", "will", "can", "use", "apply", "also", "then", "mein", "baar",
}  # fmt: skip
_FILLER = {"for", "x", "next", "ko", "ka", "ki", "the", "per"}
# Count phrases: (regex, count code). A code on both sides must be equal.
_COUNTS = (
    (r"\b(?:once|od|1 times?|one times?)\b", "x1"),
    (r"\b(?:twice|bd|bid|2 times?|two times?)\b", "x2"),
    (r"\b(?:thrice|tds|tid|3 times?|three times?)\b", "x3"),
    (r"\b(?:qid|qds|4 times?|four times?)\b", "x4"),
    (r"\b(?:as needed|when|if needed|if fever|prn|sos|only if|only when)\b", "sos"),
)
_PERIOD_WORDS = {"week", "month", "hour", "alternate"}
_COUNT_CODES = {"x1", "x2", "x3", "x4"}
_COUNT_WORDS = {
    "when", "needed", "as", "if", "prn", "sos", "only", "once", "od", "twice", "bd", "bid",
    "thrice", "tds", "tid", "qid", "qds", "times", "time", "daily",
}  # fmt: skip


def v3_text(value: object, attr: str | None = None) -> str:
    """v2 normalisation, then Hindi words and filler words."""
    text = normalize(value, None)  # keep the words; the v2 frequency table is not applied
    text = re.sub(r"(\d)\s+%", r"\1%", text)
    text = re.sub(r"\bdo (?=din|baar|hafte|tablet|goli)", "2 ", text)  # "do din" = 2 days
    words = [_HINDI.get(w, _HINDI_NUMBERS.get(w, w)) for w in text.split()]
    text = " ".join(w for w in words if w not in _FILLER)
    text = re.sub(r"\bkhali pet\b", "empty stomach", text)
    return re.sub(r"\bday (?:mein )?(\d+) baar\b", r"\1 times a day", text)


def count_codes(text: str) -> set[str]:
    return {code for pattern, code in _COUNTS if re.search(pattern, text)}


def numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


_WORD = re.compile(r"\d+(?:\.\d+)?|[^\W\d_]+")


def _root(word: str) -> str:
    """Stem until nothing more is removed, so breathless and breathlessness meet."""
    while (shorter := _stem(word)) != word:
        word = shorter
    return word


def tokens(text: str) -> set[str]:
    """Stemmed content words and numbers. Count words are left out (compared as count codes)."""
    return {
        _root(w)
        for w in _WORD.findall(text)
        if w not in STOPWORDS
        and w not in _EXTRA_STOP
        and w not in _COUNT_WORDS
        and w not in NEGATION_WORDS
    }


def negations(text: str) -> set[str]:
    return {w for w in _WORD.findall(text) if w in NEGATION_WORDS}


def _covered(
    gold: str, pred_pool: str, pred_own: str, gold_pool: str, ignore: frozenset[str] = frozenset()
) -> bool:
    """Every gold word and number is in the predicted pool; the predicted slot adds no number or
    negation that the gold medicine does not have somewhere (another slot counts)."""
    if not tokens(gold) - ignore <= tokens(pred_pool):
        return False
    if not numbers(gold) <= numbers(pred_pool):
        return False
    if not negations(gold) <= negations(pred_pool):
        return False
    return numbers(pred_own) <= numbers(gold_pool) and negations(pred_own) <= negations(gold_pool)


def name_match(gold: str, pred: str) -> bool:
    g, p = v3_text(gold), v3_text(pred)
    if g == p:
        return True
    tg, tp = tokens(g), tokens(p)
    if not tg or not tp:
        return False
    if tg == tp:
        return True
    small, big = (tg, tp) if len(tg) <= len(tp) else (tp, tg)
    return small <= big and (big - small) <= FORM_WORDS


def _attr_match(attr: str, gold: str | None, pred: str | None, g_pool: str, p_pool: str) -> bool:
    if gold is None and pred is None:
        return True
    if gold is None or pred is None:
        # Same fact in another slot: the filled side's words are all in the other side's pool.
        filled, pool = (pred, g_pool) if gold is None else (gold, p_pool)
        if attr in ("medicine_name", "strength") or not filled:
            return False
        filled = v3_text(filled)
        if not count_codes(filled) <= count_codes(pool):
            return False
        return _covered(filled, pool, filled, filled) if tokens(filled) else False
    ng, np_ = normalize(gold, attr), normalize(pred, attr)
    if ng == np_ or (
        attr == "instructions"
        and values_match(np_, ng, True)
        and negations(ng) == negations(np_)  # v2 only looks at the first word for negation
    ):
        return True
    g, p = v3_text(gold, attr), v3_text(pred, attr)
    if g == p:
        return True
    if attr == "strength":
        return False
    cg, cp = count_codes(g), count_codes(p)
    if attr in ("frequency", "route", "instructions"):
        whole = p_pool or p
        if not cg <= count_codes(whole):
            return False
        if (cp & _COUNT_CODES) - cg:
            return False
        if (tokens(p) & _PERIOD_WORDS) - tokens(g):  # "once a week" is not "once a day"
            return False
        return _covered(g, whole, p, g_pool, frozenset({"day"}))  # "a day" is part of the count
    if cg and cp and cg != cp:
        return False
    if numbers(g) != numbers(p):
        return False
    return _covered(g, p, p, g)


def med_view(med) -> dict[str, str | None]:
    return {a: (str(getattr(med, a).value) if getattr(med, a).value is not None else None)
            for a in MEDICATION_ATTRS}  # fmt: skip


def pool(view: dict[str, str | None]) -> str:
    return " ".join(
        v3_text(view[a]) for a in ("dose", "frequency", "route", "instructions") if view[a]
    )


def attr_matches_v3(attr: str, gold_view: dict, pred_view: dict) -> bool:
    if attr == "medicine_name":
        return name_match(gold_view[attr], pred_view[attr])
    return _attr_match(attr, gold_view[attr], pred_view[attr], pool(gold_view), pool(pred_view))


def med_exact_flags(expected: Prescription, final: Prescription | None) -> list[tuple[str, bool]]:
    """(gold medicine name, exact under v3) for each gold medicine. One predicted medicine each."""
    gold = [med_view(m) for m in expected.medications if m.medicine_name.value is not None]
    pred = [med_view(m) for m in (final.medications if final else []) if m.medicine_name.value]
    used: set[int] = set()
    flags = []
    for g in gold:
        ok = False
        for i, p in enumerate(pred):
            if i in used or not name_match(g["medicine_name"], p["medicine_name"]):
                continue
            used.add(i)
            ok = all(attr_matches_v3(a, g, p) for a in EXACT_MED_ATTRS)
            break
        flags.append((g["medicine_name"], ok))
    return flags


def med_exact_v3(expected: Prescription, final: Prescription | None) -> tuple[int, int]:
    """(exact medicines, expected medicines)."""
    flags = med_exact_flags(expected, final)
    return sum(ok for _, ok in flags), len(flags)


def config_of(run_name: str, pipeline: str) -> str:
    """c2 runs with the repair loop are named ...-c2_repair; the summary says only c2."""
    return "c2_repair" if run_name.endswith("c2_repair") else pipeline


def rescore_run(run_dir: Path, golden_dir: Path | None = None, label: str | None = None) -> dict:
    """v2 numbers come from the run's own summary.json; v3 is recomputed from saved outputs."""
    summary = json.loads((run_dir / "summary.json").read_text())
    cases = {c.case_id: c for c in load_cases(golden_dir or REPO_ROOT / "eval/golden", "dev")}
    exact = total = raw_exact = 0
    lost: list[str] = []  # exact in the raw model output, not exact in the final output
    for line in (run_dir / "cases.jsonl").read_text().splitlines():
        rec = json.loads(line)
        final = Prescription.model_validate(rec["prescription"]) if rec["prescription"] else None
        raw = (
            Prescription.model_validate(rec["raw_prescription"])
            if rec["raw_prescription"]
            else None
        )
        expected = cases[rec["case_id"]].expected
        f_flags, r_flags = med_exact_flags(expected, final), med_exact_flags(expected, raw)
        exact, total = exact + sum(ok for _, ok in f_flags), total + len(f_flags)
        raw_exact += sum(ok for _, ok in r_flags)
        lost += [
            f"{rec['case_id']}|{name}"
            for (name, f), (_, r) in zip(f_flags, r_flags, strict=True)
            if r and not f
        ]
    return {
        "run": run_dir.name,
        "pipeline": label or config_of(run_dir.name, summary["pipeline"]),
        "med_exact_recall_v2": summary["med_exact_recall"],
        "med_exact_recall_v3": round(exact / total, 4) if total else None,
        "med_exact": exact,
        "med_expected": total,
        "med_exact_raw_v3": raw_exact,
        "lost_after_model_v3": lost,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Re-score saved runs with checker v3 (meds).")
    parser.add_argument("runs", nargs="+")
    parser.add_argument("--out", help="write the table as JSON here")
    args = parser.parse_args()
    rows = []
    for item in args.runs:  # "folder" or "label=folder"
        label, _, folder = item.rpartition("=")
        rows.append(rescore_run(Path(folder), label=label or None))
    print("run | pipeline | med exact recall v2 | v3 | exact/expected (v3)")
    for r in rows:
        print(
            f"{r['run']} | {r['pipeline']} | {r['med_exact_recall_v2']} | "
            f"{r['med_exact_recall_v3']} | {r['med_exact']}/{r['med_expected']}"
        )
    by = {}
    for r in rows:
        by.setdefault(r["pipeline"], []).append(r)
    print("\nmean over runs:")
    means = {}
    for pipe, rs in by.items():
        v2 = statistics.mean(x["med_exact_recall_v2"] for x in rs)
        v3 = statistics.mean(x["med_exact_recall_v3"] for x in rs)
        raw = statistics.mean(x["med_exact_raw_v3"] for x in rs)
        lost = statistics.mean(len(x["lost_after_model_v3"]) for x in rs)
        means[pipe] = {
            "runs": len(rs),
            "v2": round(v2, 4),
            "v3": round(v3, 4),
            "raw_exact_v3_mean": round(raw, 1),
            "lost_after_model_v3_mean": round(lost, 1),
        }
        print(
            f"{pipe}: runs={len(rs)} v2={v2:.4f} v3={v3:.4f} "
            f"raw-exact(v3)={raw:.1f} lost-after-model(v3)={lost:.1f}"
        )
        cnt = {}
        for x in rs:
            for k in x["lost_after_model_v3"]:
                cnt[k] = cnt.get(k, 0) + 1
        for k, v in sorted(cnt.items()):
            print(f"    lost {k}: {v} of {len(rs)} runs")
    if args.out:
        Path(args.out).write_text(json.dumps({"runs": rows, "means": means}, indent=2) + "\n")


if __name__ == "__main__":
    main()
