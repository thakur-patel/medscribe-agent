"""The team graph end to end, offline: a scripted FakeLLM stands in for every model call."""

from __future__ import annotations

import json

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from pydantic import ValidationError

from medscribe.agents.medication_agent import MedicationCandidateAgent
from medscribe.agents.team.config import TeamConfig
from medscribe.agents.team.graph import TeamServices, create_team_graph, initial_state
from medscribe.agents.team.merge import merge_to_c1
from medscribe.agents.team.messages import HandOff, PlanOut, PlanStepOut
from medscribe.agents.team.supervisor import normalise_plan
from medscribe.guardrails.approval import content_hash
from medscribe.llm import FakeLLM
from medscribe.pipeline.post_check import post_check
from tests.team.helpers import (
    TRANSCRIPT,
    FakeFormulary,
    act,
    finish,
    propose,
    step,
)

PLAN = {
    "steps": [
        {
            "owner": "intake_specialist",
            "goal": "Record name, age, fever, allergy.",
            "sections": ["patient_details", "chief_complaints", "duration", "allergies"],
            "expected_check": "name and age cite u02",
        },
        {
            "owner": "medication_specialist",
            "goal": "Record paracetamol.",
            "sections": ["medications"],
            "expected_check": "1 medicine",
        },
        {
            "owner": "diagnosis_advice_specialist",
            "goal": "Record diagnosis and advice.",
            "sections": ["diagnosis", "advice", "follow_up"],
            "expected_check": "diagnosis cites u04",
        },
    ],
    "expected_medicines": ["paracetamol"],
}

INTAKE = step(
    propose("patient_details.name", "Sunita Verma", ["u02"], "Sunita Verma"),
    propose("patient_details.age", "42", ["u02"], "42"),
    propose("chief_complaints[0]", "Fever", ["u03"], "fever since two days"),
    propose("duration", "2 days", ["u03"], "since two days"),
    propose("allergies[0]", "No known allergies", ["u03"], "I have no allergies."),
    act("get_patient_record"),
    finish(),
)
MEDICATION = step(
    act("lookup_formulary", name="paracetamol"),
    propose("medications[0].medicine_name", "Paracetamol", ["u05"], "paracetamol"),
    propose("medications[0].strength", "500 mg", ["u05"], "500 mg"),
    propose("medications[0].dose", "1 tablet", ["u05"], "one tablet"),
    propose("medications[0].frequency", "3 times a day", ["u05"], "three times a day"),
    propose("medications[0].duration", "3 days", ["u05"], "for three days"),
    finish(),
)
DIAGNOSIS = step(
    propose("diagnosis[0]", "Viral fever", ["u04"], "viral fever"),
    propose("advice[0]", "Drink plenty of fluids", ["u06"], "Drink plenty of fluids"),
    propose("follow_up", "Review after 1 week", ["u06"], "Review after one week"),
    finish(),
)
TEMPLATES = {
    "team_plan": "ROLE=plan\n{{TRANSCRIPT}}",
    "team_intake": "ROLE=intake\n{{TASK}}\n{{TRANSCRIPT}}",
    "team_medication": "ROLE=medication\n{{TASK}}\n{{TRANSCRIPT}}",
    "team_diagnosis_advice": "ROLE=diagnosis\n{{TASK}}\n{{TRANSCRIPT}}",
}


def scripted_llm(scripts: dict[str, list[str]]) -> FakeLLM:
    def answer(messages):
        first = messages[0]["content"]
        role = first.split("\n", 1)[0].removeprefix("ROLE=")
        queue = scripts[role]
        return queue.pop(0) if queue else step(finish())

    return FakeLLM(answer)


def build(scripts=None, *, formulary=None, patient_source=None, replan=True):
    base = {
        "plan": [json.dumps(PLAN)],
        "intake": [INTAKE],
        "medication": [MEDICATION],
        "diagnosis": [DIAGNOSIS],
    }
    base.update(scripts or {})
    llm = scripted_llm(base)
    formulary = formulary or FakeFormulary({"paracetamol"})
    services = TeamServices(
        llm=llm,
        prompts=TEMPLATES,
        config=TeamConfig(),
        medication_agent=MedicationCandidateAgent(formulary),
        formulary=formulary,
        patient_source=patient_source,
    )
    graph = create_team_graph(services, MemorySaver(), enable_replan=replan)
    return graph, llm


def run(graph, *, approval_required=True, patient_id=None, rid="d1"):
    cfg = {"configurable": {"thread_id": rid}}
    state = initial_state(
        rid, TRANSCRIPT, patient_id=patient_id, approval_required=approval_required
    )
    graph.invoke(state, cfg)
    return graph.get_state(cfg), cfg


def test_full_run_reaches_the_approval_gate_and_stops_there():
    graph, llm = build()
    snap, cfg = run(graph)
    assert snap.next == ("doctor_approval_gate",)
    values = snap.values
    assert values["status"] == "pending_review"
    package = values["review_package"]
    assert package["doctor_approval_required"] is True
    assert package["plan_report"]["initial_plan"]["steps"][0]["owner"] == "intake_specialist"
    assert len(package["team_report"]["handoffs"]) == 3
    assert "approval_decision" not in values  # no agent decided anything


def test_the_offline_prescription_is_valid_and_nothing_is_invented():
    graph, _ = build()
    snap, _ = run(graph)
    from medscribe.schemas import Prescription

    rx = Prescription.model_validate(snap.values["prescription"])
    assert rx.patient_details.name.value == "Sunita Verma" and rx.patient_details.age.value == 42
    assert rx.medications[0].medicine_name.value == "Paracetamol"
    assert rx.medications[0].route.value is None and rx.medications[0].route.flag == "missing"
    _, drops = post_check(rx, TRANSCRIPT)
    assert drops == []
    for path, field in rx.iter_fields():
        if field.value is not None:
            assert field.evidence and all(e in TRANSCRIPT.by_id() for e in field.evidence), path


def test_approval_is_bound_to_the_exact_draft_and_needs_a_doctor():
    graph, _ = build()
    snap, cfg = run(graph)
    package = snap.values["review_package"]
    good = content_hash("d1", package["prescription"])
    # wrong hash: the gate asks again and the graph stays waiting
    graph.invoke(
        Command(resume={"status": "approved", "doctor": "dr-1", "content_hash": "bad"}), cfg
    )
    assert graph.get_state(cfg).next == ("doctor_approval_gate",)
    graph.invoke(Command(resume={"status": "approved", "content_hash": good}), cfg)  # no doctor
    assert graph.get_state(cfg).next == ("doctor_approval_gate",)
    graph.invoke(
        Command(resume={"status": "approved", "doctor": "dr-1", "content_hash": good}), cfg
    )
    final = graph.get_state(cfg)
    assert final.next == () and final.values["status"] == "approved"


def test_the_gate_node_is_the_c2_gate_function():
    graph, _ = build()
    bound = graph.nodes["doctor_approval_gate"].bound
    assert "create_c2_graph" in bound.func.__qualname__
    assert bound.func.__name__ == "approval_gate"


def test_no_approval_when_not_required_is_the_eval_path_only():
    graph, _ = build()
    snap, _ = run(graph, approval_required=False, rid="e1")
    assert snap.next == () and snap.values["status"] == "pending_review"


# ---- merge runs the same checks ----


def test_merge_runs_the_post_check_and_c1_grounding():
    draft = {
        "diagnosis[0]": {
            "value": "Fever",
            "evidence": ["u03"],  # a patient line: the speaker rule must drop it
            "quote": "fever since two days",
            "flag": None,
        },
        "duration": {
            "value": "2 days",
            "evidence": ["u03"],
            "quote": "since two days",
            "flag": None,
        },
    }
    result, _ = merge_to_c1(draft, TRANSCRIPT)
    assert result.ok
    assert result.prescription.diagnosis[0].value is None
    assert result.prescription.diagnosis[0].flag == "needs_doctor_check"
    assert any(d.path == "diagnosis[0]" for d in result.drops)
    assert result.prescription.duration.value == "2 days"
    assert result.grounding_report  # C1 grounding ran


# ---- replan triggers ----

FLAG_REPLAN = step(
    propose(
        "medications[0].medicine_name",
        "Paracetamol",
        ["u05"],
        "paracetamol",
        flag="needs_doctor_check",
    ),
    finish(),
)


def test_replan_unrecognised_medicine_changes_the_plan_and_flags_the_drug():
    graph, llm = build({"medication": [MEDICATION, FLAG_REPLAN]}, formulary=FakeFormulary(set()))
    snap, _ = run(graph)
    v = snap.values
    events = v["replans"]
    assert [e["trigger"] for e in events] == ["unrecognised_medicine"]
    e = events[0]
    assert e["acted"] and len(e["plan_after"]) == len(e["plan_before"]) + 1
    assert e["plan_after"][-1]["added_by"] == "replan"
    assert e["tool_result"]["unrecognised"][0]["name"] == "Paracetamol"
    assert v["plan"]["version"] == 2 and v["plan"]["steps"][-1]["status"] == "done"
    assert v["prescription"]["medications"][0]["medicine_name"]["flag"] == "needs_doctor_check"
    assert v["prescription"]["medications"][0]["medicine_name"]["value"] == "Paracetamol"
    assert snap.next == ("doctor_approval_gate",)


def test_replan_code_sets_the_flag_even_if_the_agent_does_not():
    graph, _ = build({"medication": [MEDICATION, step(finish())]}, formulary=FakeFormulary(set()))
    snap, _ = run(graph)
    name = snap.values["prescription"]["medications"][0]["medicine_name"]
    assert name["flag"] == "needs_doctor_check" and name["value"] == "Paracetamol"


def test_replan_record_conflict_flags_for_the_doctor_and_never_merges_the_record():
    record = {"allergies": ["Penicillin"], "medical_history": ["asthma"], "medication_history": []}
    graph, llm = build(patient_source=lambda pid: record)
    snap, _ = run(graph, patient_id="p1")
    v = snap.values
    assert [e["trigger"] for e in v["replans"]] == ["record_conflict"]
    assert v["plan"]["steps"][-1]["executor"] == "code"
    allergy = v["prescription"]["allergies"][0]
    assert allergy["flag"] == "needs_doctor_check" and allergy["value"] == "No known allergies"
    assert "Penicillin" not in json.dumps(v["prescription"])  # context only, never merged
    assert v["conflicts"][0]["record_allergies"] == ["Penicillin"]
    assert v["review_package"]["team_report"]["conflicts"]


def test_replan_open_question_reruns_that_specialist_once():
    asking = step(
        propose("diagnosis[0]", "Viral fever", ["u04"], "viral fever"),
        finish(["Is follow-up stated?"]),
    )
    answer = step(
        propose("follow_up", "Review after 1 week", ["u06"], "Review after one week"), finish()
    )
    graph, llm = build({"diagnosis": [asking, answer]})
    snap, _ = run(graph)
    v = snap.values
    assert [e["trigger"] for e in v["replans"]] == ["open_question"]
    assert v["prescription"]["follow_up"]["value"] == "Review after 1 week"


def test_only_one_replan_per_run():
    record = {"allergies": ["Penicillin"]}
    asking = step(finish(["something unclear"]))
    graph, _ = build(
        {"medication": [MEDICATION, step(finish())], "diagnosis": [asking]},
        formulary=FakeFormulary(set()),
        patient_source=lambda pid: record,
    )
    snap, _ = run(graph, patient_id="p1")
    events = snap.values["replans"]
    assert [e["trigger"] for e in events] == [
        "unrecognised_medicine",
        "record_conflict",
        "open_question",
    ]
    assert [e["acted"] for e in events] == [True, False, False]
    assert events[1]["note"] == "replan limit: one per run"
    assert snap.values["plan"]["version"] == 2


def test_replan_off_records_the_trigger_but_does_not_change_the_plan():
    graph, _ = build(formulary=FakeFormulary(set()), replan=False)
    snap, _ = run(graph)
    e = snap.values["replans"][0]
    assert e["trigger"] == "unrecognised_medicine" and e["acted"] is False
    assert snap.values["plan"]["version"] == 1
    assert e["plan_before"] == e["plan_after"]


def test_no_trigger_means_no_replan():
    graph, _ = build()
    snap, _ = run(graph)
    assert snap.values["replans"] == [] and snap.values["plan"]["version"] == 1


# ---- plan and hand-off schemas ----


def test_a_bad_plan_is_repaired_in_code():
    out = PlanOut(
        steps=[
            PlanStepOut(
                owner="medication_specialist",
                goal="g",
                sections=["medications", "advice"],
                expected_check="c",
            ),
            PlanStepOut(
                owner="medication_specialist", goal="again", sections=[], expected_check="c"
            ),
        ],
        expected_medicines=["paracetamol", " "],
    )
    plan = normalise_plan(out)
    assert [s.owner for s in plan.steps] == [
        "intake_specialist",
        "medication_specialist",
        "diagnosis_advice_specialist",
    ]
    assert plan.steps[1].sections == ["medications"]
    assert plan.expected_medicines == ["paracetamol"]
    assert any("dropped a second step" in n for n in plan.notes)


def test_an_unparseable_plan_falls_back_to_the_default_plan():
    graph, _ = build({"plan": ["not json"]})
    snap, _ = run(graph)
    assert snap.values["initial_plan"]["source"] == "default"
    assert len(snap.values["initial_plan"]["steps"]) == 3


def test_handoff_is_validated():
    ok = HandOff(
        from_agent="intake_specialist", step_id="s1", sections=[], fields=[], status="complete"
    )
    assert ok.to_agent == "supervisor"
    with pytest.raises(ValidationError):
        HandOff(from_agent="rogue_agent", step_id="s1", sections=[], fields=[], status="complete")
    with pytest.raises(ValidationError):
        HandOff(from_agent="intake_specialist", step_id="s1", sections=[], fields=[], status="done")
    with pytest.raises(ValidationError):
        HandOff(
            from_agent="intake_specialist",
            step_id="s1",
            sections=[],
            fields=[],
            status="complete",
            x=1,
        )


def test_every_node_has_a_summary():
    graph, _ = build()
    snap, _ = run(graph)
    nodes = [s["node"] for s in snap.values["node_summaries"]]
    assert nodes == [
        "plan",
        "intake_specialist",
        "medication_specialist",
        "diagnosis_advice_specialist",
        "supervisor_review",
        "merge",
        "team_report",
    ]
    assert all(s["summary"] for s in snap.values["node_summaries"])


def test_budget_is_shared_by_the_whole_team():
    graph, llm = build()
    snap, _ = run(graph)
    usage = snap.values["usage"]
    assert usage["llm_calls"] == len(llm.calls) == 4  # plan + 3 specialists
    assert usage["tool_calls"] > 0


def test_a_tiny_budget_ends_the_team_with_empty_flagged_fields():
    graph, llm = build()
    services_budget = TeamConfig(budget={"max_llm_calls": 1})
    from medscribe.agents.team.graph import TeamServices as TS

    services = TS(
        llm=llm,
        prompts=TEMPLATES,
        config=services_budget,
        medication_agent=MedicationCandidateAgent(FakeFormulary()),
        formulary=FakeFormulary(),
    )
    g = create_team_graph(services, MemorySaver())
    cfg = {"configurable": {"thread_id": "b1"}}
    g.invoke(initial_state("b1", TRANSCRIPT, approval_required=True), cfg)
    v = g.get_state(cfg).values
    assert v["usage"]["exhausted_reason"] == "max_llm_calls"
    assert {h["status"] for h in v["handoffs"]} == {"budget_exhausted"}
    rx = v["prescription"]
    assert rx["patient_details"]["name"]["value"] is None
    assert rx["patient_details"]["name"]["flag"] == "missing"
