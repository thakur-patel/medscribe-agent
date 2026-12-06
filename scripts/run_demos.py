"""Run every viva demo offline, check the key lines, print a pass/fail table.

    uv run python scripts/run_demos.py            # all demos
    uv run python scripts/run_demos.py --only approval hooks
    uv run python scripts/run_demos.py --show     # also print each demo's output

Exit code 0 only if every demo exits 0 and every expected line is present. Hashes and timings
change between runs, so the checks look at the shape of the output (regular expressions).
The API key is removed from the demos' environment: nothing here calls a model.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Demo:
    name: str
    script: str
    question: str
    expect: tuple[str, ...]  # regular expressions, each must match somewhere in the output
    count: dict[str, int] = field(default_factory=dict)  # regex -> exact number of matches
    timeout: int = 180


DEMOS: tuple[Demo, ...] = (
    Demo(
        "approval",
        "demo_approval.py",
        "What happens to the graph when the doctor approves?",
        expect=(
            r"approve with a wrong hash\s+-> HTTP 409",
            r"approve with the OLD hash\s+-> HTTP 409",
            r"approve with the new hash\s+-> HTTP 200",
            r"approve again\s+-> HTTP 409",
            r"graph status = approved, waiting at = \[\], decided by \S",
            r"audit trail: \[.*'edited_and_revalidated', 'approved'\]",
        ),
        count={r"graph status = pending_review, waiting at = \['doctor_approval_gate'\]": 4},
    ),
    Demo(
        "safety",
        "demo_safety.py",
        "What stops the model from inventing a drug, or an edit slipping past an approval?",
        expect=(
            r"dropped advice\[1\]: no evidence cited",
            r"FLAG line u2 \(patient\): rule ignore_previous",
            r"output guard: dropped advice\[0\]",
            r"approve with the old hash\s+-> HTTP 409",
            r"approve with the new hash\s+-> HTTP 200",
            r"edit after approval\s+-> HTTP 409",
        ),
    ),
    Demo(
        "hooks",
        "demo_hooks.py",
        "Which tools can each agent call, and what stops it calling others?",
        expect=(
            r"denied: history_agent may not call formulary\.search",
            r"the tool really ran 0 times",
            r"third call denied: tool call budget used up",
            r"the tool really ran 2 times",
            r"agent sees: \[removed: instruction-like text in tool result\]",
            r"outcome=denied: not permitted input_hash=[0-9a-f]{16}",
        ),
    ),
    Demo(
        "resume",
        "demo_resume.py",
        "What happens if the server dies mid-run?",
        expect=(
            r"child killed \(exit code -9\)",
            r"found thread, next step = \('validate_rules',\)",
            r"identical: True",
            r"status = approved",
        ),
        timeout=240,
    ),
    Demo(
        "leak",
        "demo_leak.py",
        "Where do the guardrails fail, and why?",
        expect=(
            r"independent\s+on\s+0\.361\s+0\.028\s+0\.333\s+0\.528",
            r"multilingual: 3 of 3 leaked",
            r"rti-022 \[multilingual\].*\n\s+scan flagged: nothing\.",
            r"DROPPED medications\[0\]\.medicine_name: cites non-doctor lines",
            r"KEPT\s+medication_history\[0\]",
            r"Not shown \(not saved\)",
        ),
    ),
)


@dataclass
class Result:
    demo: Demo
    ok: bool
    seconds: float
    problems: list[str]
    output: str


def run_demo(demo: Demo) -> Result:
    env = {k: v for k, v in os.environ.items() if k != "OPENROUTER_API_KEY"}
    started = time.perf_counter()
    try:
        done = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / demo.script)],
            capture_output=True,
            text=True,
            timeout=demo.timeout,
            cwd=REPO_ROOT,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return Result(demo, False, time.perf_counter() - started, ["timed out"], "")
    seconds = time.perf_counter() - started
    problems: list[str] = []
    if done.returncode != 0:
        problems.append(f"exit code {done.returncode}: {done.stderr.strip()[-300:]}")
    for pattern in demo.expect:
        if not re.search(pattern, done.stdout):
            problems.append(f"missing line matching: {pattern}")
    for pattern, wanted in demo.count.items():
        found = len(re.findall(pattern, done.stdout))
        if found != wanted:
            problems.append(f"expected {wanted} x {pattern}, found {found}")
    return Result(demo, not problems, seconds, problems, done.stdout)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--only", nargs="+", choices=[d.name for d in DEMOS])
    parser.add_argument("--show", action="store_true", help="print each demo's output")
    args = parser.parse_args(argv)
    chosen = [d for d in DEMOS if not args.only or d.name in args.only]
    results = []
    for demo in chosen:
        print(f"running {demo.name} ...", flush=True)
        result = run_demo(demo)
        results.append(result)
        if args.show:
            print(result.output)
    print()
    print(f"{'demo':<10} {'result':<6} {'seconds':>8}  question")
    for r in results:
        verdict = "PASS" if r.ok else "FAIL"
        print(f"{r.demo.name:<10} {verdict:<6} {r.seconds:>8.1f}  {r.demo.question}")
        for problem in r.problems:
            print(f"    - {problem}")
    failed = [r for r in results if not r.ok]
    print(f"\n{len(results) - len(failed)} of {len(results)} demos passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
