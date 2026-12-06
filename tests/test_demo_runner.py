"""The one-command demo runner works offline, and it fails when a demo's output is wrong."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import run_demos  # noqa: E402


def test_every_demo_passes_offline(monkeypatch, capsys):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert run_demos.main([]) == 0
    out = capsys.readouterr().out
    assert f"{len(run_demos.DEMOS)} of {len(run_demos.DEMOS)} demos passed" in out
    for demo in run_demos.DEMOS:
        assert demo.name in out


def test_runner_reports_a_missing_expected_line():
    bad = run_demos.Demo(
        "bad", "demo_hooks.py", "q", expect=(r"this line is never printed",), count={}
    )
    result = run_demos.run_demo(bad)
    assert not result.ok
    assert "missing line matching" in result.problems[0]


def test_runner_reports_a_wrong_count():
    bad = run_demos.Demo("bad", "demo_hooks.py", "q", expect=(), count={r"denied": 99})
    assert not run_demos.run_demo(bad).ok


def test_runner_exits_non_zero_when_a_demo_fails(monkeypatch):
    broken = run_demos.Demo("approval", "demo_hooks.py", "q", expect=(r"nope",))
    monkeypatch.setattr(run_demos, "DEMOS", (broken,))
    assert run_demos.main(["--only", "approval"]) == 1
