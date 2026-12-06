"""The E1 comparison tool works on a run folder written like eval.run writes it."""

from __future__ import annotations

import json

from eval.cases import load_cases
from eval.run import summarize
from medscribe.agents.team.compare import analyse, project, tables
from medscribe.agents.team.config import load_team_config
from medscribe.agents.team.oracle import run_oracle
from medscribe.agents.team.runner import agent_summary
from medscribe.config import REPO_ROOT
from medscribe.schemas import Prescription


def test_project_keeps_only_the_named_sections():
    cases = load_cases(REPO_ROOT / "eval/golden", "dev")[:1]
    rx = cases[0].expected
    only_meds = project(rx, ("medications",))
    assert only_meds.medications and not only_meds.diagnosis
    assert only_meds.patient_details.name.value is None
    assert project(None, ("medications",)) is None
    assert isinstance(only_meds, Prescription)


def test_tables_from_a_saved_oracle_run(tmp_path):
    cases = load_cases(REPO_ROOT / "eval/golden", "dev")[:5]
    records = run_oracle("agent_team", cases, load_team_config())
    meta = {"name": "x", "split": "dev", "pipeline": "agent_team", "model": "oracle"}
    summary = summarize(records, meta)
    summary["agent"] = agent_summary(records)
    (tmp_path / "summary.json").write_text(json.dumps(summary))
    (tmp_path / "cases.jsonl").write_text("\n".join(json.dumps(r) for r in records))
    text = tables({"oracle": analyse(tmp_path)})
    assert "| oracle | agent_team | oracle | 5 x 1 |" in text
    assert "medications" in text and "Trajectory checks" in text
