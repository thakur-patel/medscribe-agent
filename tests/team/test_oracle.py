"""The gold-replay harness runs the real code path on dev cases, with no model."""

from __future__ import annotations

from eval.cases import load_cases
from medscribe.agents.team.config import load_team_config
from medscribe.agents.team.oracle import run_oracle
from medscribe.agents.team.runner import agent_summary
from medscribe.config import REPO_ROOT


def test_oracle_replay_runs_both_pipelines_on_dev_cases():
    cases = load_cases(REPO_ROOT / "eval/golden", "dev")[:6]
    team = load_team_config()
    for pipeline in ("agent_single", "agent_team"):
        records = run_oracle(pipeline, cases, team)
        assert all(r["ok"] for r in records)
        assert all(r["metrics"]["raw_invented"] == 0 for r in records)
        s = agent_summary(records)
        assert s["denied_calls_total"] == 0 and s["budget_exhausted_runs"] == 0
        assert s["crashed_runs"] == 0 and s["runs"] == 6


def test_the_single_agent_and_the_team_get_the_same_budget():
    team = load_team_config()
    assert team.budget.max_llm_calls == 12
    shares = team.shares
    total = (
        shares.plan
        + shares.intake_specialist
        + shares.medication_specialist
        + shares.diagnosis_advice_specialist
        + shares.replan
    )
    assert total <= team.budget.max_llm_calls  # the team's shares fit inside the shared budget
    assert team.single.max_steps <= team.budget.max_llm_calls
