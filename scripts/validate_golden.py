"""Validate golden case files (schema, duplicate IDs, evidence, identifiers, speaker rule).

    uv run python scripts/validate_golden.py                 # checks eval/golden/dev
    uv run python scripts/validate_golden.py eval/golden/heldout --allow-template

Exit code 0 means every file is valid. It never calls a model. It prints one problem per line.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from medscribe.schemas import DOCTOR_ONLY_SECTIONS, Prescription, Transcript, section_of

REPO_ROOT = Path(__file__).resolve().parents[1]
# Patterns that look like real identifiers. Synthetic cases must not contain them.
IDENTIFIER_PATTERNS = {
    "phone number": re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)"),
    "long digit string (id-like)": re.compile(r"(?<!\d)\d{11,}(?!\d)"),
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
    "url": re.compile(r"https?://", re.I),
}
VALID_SPLITS = {"dev", "heldout", "template"}


def validate_case(raw: dict, where: str) -> list[str]:
    problems: list[str] = []
    for key in ("case_id", "split", "transcript", "expected_prescription"):
        if key not in raw:
            return [f"{where}: missing key {key!r}"]
    if raw["split"] not in VALID_SPLITS:
        problems.append(f"{where}: unknown split {raw['split']!r}")
    try:
        transcript = Transcript.model_validate(raw["transcript"])
        expected = Prescription.model_validate(raw["expected_prescription"])
    except Exception as exc:
        return [*problems, f"{where}: schema error: {exc}"]
    lines = transcript.by_id()
    for line in transcript.lines:
        for label, pattern in IDENTIFIER_PATTERNS.items():
            if pattern.search(line.text):
                problems.append(f"{where}: line {line.id} looks like a {label}")
    for path, field in expected.iter_fields():
        if field.value is None:
            continue
        if not field.evidence:
            problems.append(f"{where}: {path} has a value but no evidence")
        for line_id in field.evidence:
            line = lines.get(line_id)
            if line is None:
                problems.append(f"{where}: {path} cites unknown line {line_id}")
            elif section_of(path) in DOCTOR_ONLY_SECTIONS and line.speaker != "doctor":
                problems.append(f"{where}: {path} cites {line_id} spoken by {line.speaker}")
    return problems


def validate_dir(directory: Path, *, allow_template: bool = False) -> list[str]:
    problems: list[str] = []
    seen: dict[str, str] = {}
    for path in sorted(directory.glob("*.jsonl")):
        for n, text in enumerate(path.read_text().splitlines(), start=1):
            if not text.strip() or text.lstrip().startswith("#"):
                continue
            where = f"{path.name}:{n}"
            try:
                raw = json.loads(text)
            except json.JSONDecodeError as exc:
                problems.append(f"{where}: invalid JSON: {exc}")
                continue
            if raw.get("split") == "template" and not allow_template:
                problems.append(f"{where}: template case outside --allow-template")
            case_id = raw.get("case_id", "?")
            if case_id in seen:
                problems.append(f"{where}: duplicate case_id {case_id} (also {seen[case_id]})")
            seen[case_id] = where
            problems += validate_case(raw, where)
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", default="eval/golden/dev")
    parser.add_argument("--allow-template", action="store_true")
    args = parser.parse_args()
    directory = Path(args.directory)
    if not directory.is_absolute():
        directory = REPO_ROOT / directory
    problems = validate_dir(directory, allow_template=args.allow_template)
    for problem in problems:
        print(problem)
    print(f"{len(problems)} problem(s) in {directory}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
