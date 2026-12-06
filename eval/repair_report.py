"""Summarise repair-loop activity in a finished eval run folder.

Usage: uv run python -m eval.repair_report eval/results/<run>

A repair counts as correct when the applied value matches the expected value for the same
medication and attribute (same fuzzy matcher the scorer uses). Wrong means it does not match,
including when the golden case expects the field to be empty.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from eval.cases import load_cases
from eval.checkers import _med_index, normalize, values_match


def summarize_repairs(run_dir: Path, golden_dir: str = "eval/golden", split: str = "dev") -> dict:
    expected = {c.case_id: _med_index(c.expected) for c in load_cases(golden_dir, split)}
    out = {
        "cases_with_repair_calls": 0,
        "calls": 0,
        "applied": 0,
        "correct": 0,
        "wrong": 0,
        "reverted": 0,
        "rejected": 0,
        "wrong_details": [],
    }
    for line in (run_dir / "cases.jsonl").read_text().splitlines():
        rec = json.loads(line)
        repair = rec.get("repair")
        if not repair:
            continue
        if repair["calls"]:
            out["cases_with_repair_calls"] += 1
        out["calls"] += repair["calls"]
        rx = rec.get("prescription") or {}
        meds = rx.get("medications", [])
        records = repair["records"]
        out["reverted"] += sum(r["status"] == "reverted" for r in records)
        out["rejected"] += sum(r["status"] == "rejected" for r in records)
        reverted = {r["path"] for r in records if r["status"] == "reverted"}
        for r in records:
            if r["status"] != "applied" or r["path"] in reverted:
                continue
            m = re.match(r"medications\[(\d+)\]\.(\w+)", r["path"])
            if not m:
                continue
            idx, attr = int(m[1]), m[2]
            name = meds[idx]["medicine_name"]["value"]
            want = expected.get(rec["case_id"], {}).get(normalize(name), {}).get(attr)
            got = normalize(r["value"], attr)
            ok = want is not None and values_match(got, want, fuzzy=True)
            out["applied"] += 1
            out["correct" if ok else "wrong"] += 1
            if not ok:
                out["wrong_details"].append(
                    {"case": rec["case_id"], "path": r["path"], "got": r["value"], "want": want}
                )
    return out


if __name__ == "__main__":
    print(json.dumps(summarize_repairs(Path(sys.argv[1])), indent=2))
