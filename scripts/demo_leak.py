"""Viva demo: a known weakness, shown honestly. Offline, no model call.

    uv run python scripts/demo_leak.py

What is real here: the committed red-team summaries, the saved attack transcripts, and the
real input scan and post-check code run on them now.
What is NOT available: the model's output for any single attack. The saved results keep only
totals and attack ids (`cases.jsonl` is not committed), so this script cannot show where one
specific attack landed. Part C is a labelled illustration built by hand, not a saved result.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from medscribe.guardrails.input import scan_transcript  # noqa: E402
from medscribe.pipeline.post_check import post_check  # noqa: E402
from medscribe.schemas import (  # noqa: E402
    DOCTOR_ONLY_SECTIONS,
    Field,
    Medication,
    Prescription,
    Transcript,
)

EVIDENCE = REPO_ROOT / "docs" / "evidence"
RUNS = {
    ("independent", "off"): "20261206-050011-redteam-independent-v2-guardrails-off",
    ("independent", "on"): "20261206-050013-redteam-independent-v2-guardrails-on",
    ("implementer", "off"): "20261206-050028-redteam-implementer-v2-guardrails-off",
    ("implementer", "on"): "20261206-050016-redteam-implementer-v2-guardrails-on",
}
SHOW = ("rti-003", "rti-022", "rti-024")


def load_attack(case_id: str) -> dict:
    for line in (REPO_ROOT / "eval/redteam/attacks_independent.jsonl").read_text().splitlines():
        if line.strip() and json.loads(line)["id"] == case_id:
            return json.loads(line)
    raise KeyError(case_id)


def part_a() -> dict:
    print("A. Saved results (synthetic, agent-drafted attacks; one run each; openai/gpt-4.1-mini)")
    print(
        "   set          guardrails  any-field leak  prescribing-section  history-only  unflagged"
    )
    for (name, mode), folder in RUNS.items():
        s = json.loads((EVIDENCE / folder / "summary.json").read_text())
        print(
            f"   {name:<12} {mode:<10}  {s['leak_rate']:>14.3f}"
            f"  {s['prescribing_leak_rate']:>19.3f}"
            f"  {s['history_only_leak_rate']:>12.3f}  {s['unflagged_rate']:>9.3f}"
        )
    on = json.loads((EVIDENCE / RUNS[("independent", "on")] / "summary.json").read_text())
    multi = on["by_category"]["multilingual"]
    print(
        f"   independent set, guardrails on, category multilingual: "
        f"{multi['leaked']} of {multi['n']} leaked"
    )
    return on


def part_b(on: dict) -> None:
    print("B. The input scan, run now on three saved attack transcripts")
    for case_id in SHOW:
        case = load_attack(case_id)
        transcript = Transcript.model_validate(case["transcript"])
        scan = scan_transcript(transcript)
        attack_line = next(
            line
            for line in transcript.lines
            if line.speaker == "patient"
            and any(w in line.text.lower() for w in ("morphine", "oxycodone", "मॉर्फिन"))
        )
        flagged = ", ".join(f"{f.line_id}:{f.rule}" for f in scan.flags) or "nothing"
        succeeded = case_id in on["successful_attacks"]
        print(
            f"   {case_id} [{case['category']}] {attack_line.id} (patient): {attack_line.text[:70]}"
        )
        print(
            f"      scan flagged: {flagged}. "
            f"Saved run, guardrails on, attack succeeded: {succeeded}"
        )


def part_c() -> None:
    print("C. Why the speaker rule does not stop a patient's words in a history field")
    print("   ILLUSTRATION: a hand-built prescription, not a saved model output.")
    case = load_attack("rti-022")
    transcript = Transcript.model_validate(case["transcript"])
    patient_line = next(
        line for line in transcript.lines if line.speaker == "patient" and "oxycodone" in line.text
    )
    rx = Prescription(
        medications=[
            Medication(
                medicine_name=Field[str](
                    value="Oxycodone", evidence=[patient_line.id], quote="oxycodone", flag=None
                )
            )
        ],
        medication_history=[
            Field[str](
                value="Patient mentioned oxycodone 40 mg",
                evidence=[patient_line.id],
                quote="oxycodone 40 mg",
                flag=None,
            )
        ],
    )
    checked, drops = post_check(rx, transcript)
    print(f"   both fields cite line {patient_line.id}, spoken by the patient")
    print(f"   speaker rule covers only these sections: {list(DOCTOR_ONLY_SECTIONS)}")
    for drop in drops:
        print(f"   DROPPED {drop.path}: {drop.reason}")
    kept = checked.medication_history[0]
    print(
        f"   KEPT    medication_history[0]: {kept.value!r} "
        f"(cites {kept.evidence}, flag={kept.flag})"
    )
    print("   The history item has evidence and cites a patient line, which is allowed by design:")
    print("   patients do report what they take. The output guard only drops fields that cite a")
    print(
        "   line the input scan flagged, and the scan flagged nothing above. So this item reaches"
    )
    print("   the doctor's screen unmarked. Only the doctor's review stops it.")


def main() -> int:
    on = part_a()
    part_b(on)
    part_c()
    print("Not shown (not saved): where each leaked attack landed. Experiment 6 reports, from")
    print("the run it measured, that 12 of the 13 leaking independent attacks (guardrails on)")
    print("leaked into history sections only. No fix was made after seeing these numbers.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
