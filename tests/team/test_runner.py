"""The eval records for agent_single and agent_team, offline."""

from __future__ import annotations

import json

from eval.cases import Case
from medscribe.agents.team.config import TeamConfig
from medscribe.agents.team.merge import build_prescription
from medscribe.agents.team.runner import agent_summary, run_single_case, run_team_case
from medscribe.llm import FakeLLM
from medscribe.schemas import Prescription
from tests.team.helpers import TRANSCRIPT, FakeFormulary, act, finish, propose, step
from tests.team.test_team_graph import DIAGNOSIS, INTAKE, MEDICATION, build

SINGLE_ALL = step(
    propose("patient_details.name", "Sunita Verma", ["u02"], "Sunita Verma"),
    propose("chief_complaints[0]", "Fever", ["u03"], "fever since two days"),
    act("lookup_formulary", name="paracetamol"),
    propose("medications[0].medicine_name", "Paracetamol", ["u05"], "paracetamol"),
    propose("medications[0].strength", "500 mg", ["u05"], "500 mg"),
    propose("diagnosis[0]", "Viral fever", ["u04"], "viral fever"),
    # a patient line for a diagnosis: rejected by the tool, so the agent gets an error
    propose("diagnosis[1]", "Antibiotic needed", ["u07"], "an antibiotic"),
    act("get_patient_record"),
    finish(),
)


def case() -> Case:
    expected = build_prescription({})
    return Case(
        "t-1", "dev", ["routine"], TRANSCRIPT, Prescription.model_validate(expected.model_dump())
    )


def test_single_agent_record_has_the_agent_block_and_scores():
    llm = FakeLLM([SINGLE_ALL, step(finish())])
    rec = run_single_case(
        case(), llm, "{{TOOLS}}{{TRANSCRIPT}}", TeamConfig(), formulary=FakeFormulary()
    )
    assert rec["pipeline"] == "agent_single" and rec["ok"]
    a = rec["agent"]
    assert a["kind"] == "single" and a["llm_calls"] == 2
    assert a["accepted"] == 5 and a["rejected"] == 1 and a["denied_calls"] == 0
    assert a["ended"] == {"single_agent": "finish"}
    assert rec["metrics"]["raw_invented"] == 0 and rec["metrics"]["final_invented"] == 0
    assert rec["prescription"]["diagnosis"][0]["value"] == "Viral fever"
    assert len(rec["prescription"]["diagnosis"]) == 1
    json.dumps(rec)  # a record must be serializable


def test_team_record_has_plan_and_trajectory():
    graph, _ = build()
    rec = run_team_case(case(), graph)
    assert rec["pipeline"] == "agent_team" and rec["ok"]
    a = rec["agent"]
    assert a["kind"] == "team" and a["llm_calls"] == 4 and a["plan_source"] == "model"
    assert a["denied_calls"] == 0 and a["budget_exhausted"] is False
    assert [k.split("#")[0] for k in a["ended"]] == [
        "intake_specialist",
        "medication_specialist",
        "diagnosis_advice_specialist",
    ]
    assert rec["metrics"]["raw_invented"] == 0
    json.dumps(rec)


def test_agent_summary_counts():
    graph, _ = build(formulary=FakeFormulary(set()))
    recs = [run_team_case(case(), graph)]
    summary = agent_summary(recs)
    assert summary["runs"] == 1 and summary["llm_calls_per_case_mean"] >= 4
    assert summary["replan_triggers"] == {"unrecognised_medicine": 1}
    assert summary["runs_with_replan"] == 1
    assert summary["denied_calls_total"] == 0
    assert agent_summary([]) == {}


def test_prompts_exist_and_are_wired_in_models_yaml():
    from medscribe.config import load_config

    cfg = load_config()
    for key in (
        "agent_single",
        "team_plan",
        "team_intake",
        "team_medication",
        "team_diagnosis_advice",
    ):
        text = cfg.prompt(key).text
        assert "{{TRANSCRIPT}}" in text and "# Role" in text and "# Examples" in text, key
    assert INTAKE and MEDICATION and DIAGNOSIS
