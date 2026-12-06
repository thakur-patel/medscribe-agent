"""eval.run accepts the agent pipelines and writes the usual files plus an `agent` block."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eval.run import run_eval
from medscribe.llm import FakeLLM
from tests.team.helpers import finish, step


def _llm() -> FakeLLM:
    # Every agent immediately finishes with nothing proposed; the plan call gets bad JSON on
    # purpose, so the default plan is used. The result is an empty prescription per case.
    return FakeLLM(lambda messages: step(finish()) if "ROLE" not in messages[0]["content"] else "x")


@pytest.mark.parametrize("name", ["agent_single", "agent_team", "agent_team_noreplan"])
def test_eval_run_writes_results_for_agent_pipelines(tmp_path: Path, name: str):
    out = run_eval(
        f"eval/configs/{name}.yaml",
        llm=_llm(),
        out_root=tmp_path,
        repeats=2,
        trace_dir=tmp_path / "traces",
    )
    summary = json.loads((out / "summary.json").read_text())
    assert summary["pipeline"] == ("agent_single" if name == "agent_single" else "agent_team")
    assert summary["repeats"] == 2 and summary["cases"] == 48
    assert summary["agent"]["runs"] == 96 and summary["agent"]["crashed_runs"] == 0
    assert summary["budget"]["max_llm_calls"] == 12
    assert summary["invented_rate_raw"] in (0, None)  # None: nothing was proposed
    rows = [json.loads(x) for x in (out / "cases.jsonl").read_text().splitlines()]
    assert len(rows) == 96 and {"agent", "prescription", "raw_prescription"} <= set(rows[0])
    if name == "agent_team_noreplan":
        assert summary["replan"] is False
