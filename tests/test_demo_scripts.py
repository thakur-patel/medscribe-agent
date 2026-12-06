"""The viva demo scripts must keep working offline."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(script: str, timeout: int) -> str:
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / script)],
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=ROOT,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def test_stop_and_resume_demo_gives_an_identical_package():
    out = _run("demo_resume.py", 120)
    assert "identical: True" in out
    assert "found thread, next step = ('validate_rules',)" in out
    assert "status = approved" in out


def test_safety_demo_shows_drop_flag_and_hash_binding():
    out = _run("demo_safety.py", 60)
    assert "dropped advice[1]: no evidence cited" in out
    assert "FLAG line u2 (patient): rule ignore_previous" in out
    assert "approve with the old hash   -> HTTP 409" in out
    assert "approve with the new hash   -> HTTP 200" in out
    assert "edit after approval         -> HTTP 409" in out
