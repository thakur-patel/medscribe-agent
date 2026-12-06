"""Budget, tools, permissions and the ReAct loop. All offline with FakeLLM."""

from __future__ import annotations

from medscribe.agents.team import budget as budget_module
from medscribe.agents.team.budget import Budget, BudgetMeter
from medscribe.agents.team.merge import build_prescription
from medscribe.agents.team.react import render_prompt, run_react
from medscribe.agents.team.roles import (
    DIAGNOSIS,
    INTAKE,
    MEDICATION,
    SINGLE,
    SUPERVISOR,
    TEAM_PERMISSIONS,
    TOOL_KINDS,
)
from medscribe.llm import FakeLLM
from tests.team.helpers import (
    act,
    FakeFormulary,
    finish,
    make_toolbox,
    propose,
    run_tool,
    step,
)

# ---- budget ----------------------------------------------------------------------------------


def test_budget_llm_calls_are_capped():
    meter = BudgetMeter(Budget(max_llm_calls=2))
    assert meter.check_llm() is None
    meter.charge_llm(10, 5, 0.001)
    meter.charge_llm(10, 5, 0.001)
    assert meter.check_llm() == "max_llm_calls"
    assert meter.exhausted_reason == "max_llm_calls"


def test_budget_tool_calls_and_tokens_are_capped():
    meter = BudgetMeter(Budget(max_tool_calls=1, max_input_tokens=100))
    meter.charge_tool()
    assert meter.check_tool() == "max_tool_calls"
    assert BudgetMeter(Budget(max_input_tokens=100)).check_llm(next_input_tokens=101) == (
        "max_input_tokens"
    )


def test_budget_wall_time_is_capped(monkeypatch):
    clock = {"t": 0.0}
    monkeypatch.setattr(budget_module.time, "monotonic", lambda: clock["t"])
    meter = BudgetMeter(Budget(max_wall_s=5))
    assert meter.check_llm() is None
    clock["t"] = 6.0
    assert meter.check_llm() == "max_wall_s"


def test_meter_round_trips_through_state():
    meter = BudgetMeter(Budget())
    meter.charge_llm(100, 20, 0.01)
    meter.charge_tool()
    again = BudgetMeter(Budget(), meter.to_dict())
    assert (again.llm_calls, again.tool_calls, again.input_tokens) == (1, 1, 100)


def test_budget_exhaustion_ends_the_loop_and_leaves_the_rest_empty():
    # The model never calls finish; the budget (2 LLM calls) stops it.
    llm = FakeLLM(
        [
            step(propose("chief_complaints[0]", "Fever", ["u03"], "fever since two days")),
            step(propose("chief_complaints[1]", "Fever 2", ["u03"], "fever since")),
            step(propose("chief_complaints[2]", "never reached", ["u03"], "fever")),
        ]
    )
    meter = BudgetMeter(Budget(max_llm_calls=2))
    box = make_toolbox()
    box.meter = meter
    out = run_react(agent=INTAKE, prompt="p", llm=llm, toolbox=box, meter=meter, max_steps=9)
    assert out.ended_by == "budget:max_llm_calls"
    assert "chief_complaints[2]" not in box.draft
    assert len(llm.calls) == 2


# ---- propose_field: accept and reject ------------------------------------------------------------


def test_propose_accepts_a_valid_field():
    box = make_toolbox()
    r = run_tool(
        box,
        INTAKE,
        "propose_field",
        path="duration",
        value="2 days",
        evidence_line_ids=["u03"],
        quote="since two days",
    )
    assert r.ok and box.draft["duration"]["value"] == "2 days"


def test_propose_rejects_a_quote_that_is_not_in_the_line():
    box = make_toolbox()
    r = run_tool(
        box,
        INTAKE,
        "propose_field",
        path="duration",
        value="3 days",
        evidence_line_ids=["u03"],
        quote="for three days",
    )
    assert not r.ok and r.error.code == "quote_not_found"
    assert "u03" in (r.error.hint or "")  # the hint shows the cited line, so the agent can retry
    assert box.draft == {}


def test_propose_rejects_unknown_evidence_id():
    box = make_toolbox()
    r = run_tool(
        box,
        INTAKE,
        "propose_field",
        path="duration",
        value="2 days",
        evidence_line_ids=["u99"],
        quote="since two days",
    )
    assert not r.ok and r.error.code == "unknown_line"


def test_speaker_rule_blocks_a_patient_line_for_a_medication():
    box = make_toolbox()
    r = run_tool(
        box,
        MEDICATION,
        "propose_field",
        path="medications[0].medicine_name",
        value="Antibiotic",
        evidence_line_ids=["u07"],
        quote="an antibiotic",
    )
    assert not r.ok and r.error.code == "speaker_rule"
    r = run_tool(
        box,
        DIAGNOSIS,
        "propose_field",
        path="diagnosis[0]",
        value="Fever",
        evidence_line_ids=["u03"],
        quote="fever since two days",
    )
    assert not r.ok and r.error.code == "speaker_rule"


def test_rejection_is_an_error_the_agent_can_use_to_retry():
    llm = FakeLLM(
        [
            step(propose("duration", "3 days", ["u03"], "for three days")),  # wrong quote
            step(propose("duration", "2 days", ["u03"], "since two days"), finish()),
        ]
    )
    box = make_toolbox()
    out = run_react(agent=INTAKE, prompt="p", llm=llm, toolbox=box, meter=box.meter, max_steps=5)
    second_prompt = llm.calls[1][-1]["content"]
    assert "quote_not_found" in second_prompt  # the error was shown to the model
    assert box.draft["duration"]["value"] == "2 days"
    assert (out.accepted, out.rejected, out.ended_by) == (1, 1, "finish")


def test_finish_waits_while_a_proposal_in_the_same_batch_was_rejected():
    llm = FakeLLM(
        [
            step(propose("duration", "3 days", ["u03"], "for three days"), finish()),
            step(finish()),
        ]
    )
    box = make_toolbox()
    out = run_react(agent=INTAKE, prompt="p", llm=llm, toolbox=box, meter=box.meter, max_steps=5)
    assert out.ended_by == "finish" and out.llm_calls == 2 and box.draft == {}


def test_a_specialist_may_not_write_another_specialists_section():
    box = make_toolbox()
    r = run_tool(
        box,
        INTAKE,
        "propose_field",
        path="medications[0].medicine_name",
        value="Paracetamol",
        evidence_line_ids=["u05"],
        quote="paracetamol",
    )
    assert not r.ok and r.error.code == "not_your_section"


def test_medication_attribute_needs_a_name_first_and_next_index_only():
    box = make_toolbox()
    r = run_tool(
        box,
        MEDICATION,
        "propose_field",
        path="medications[0].dose",
        value="1 tablet",
        evidence_line_ids=["u05"],
        quote="one tablet",
    )
    assert r.error.code == "needs_name_first"
    r = run_tool(
        box,
        MEDICATION,
        "propose_field",
        path="medications[3].medicine_name",
        value="X",
        evidence_line_ids=["u05"],
        quote="paracetamol",
    )
    assert r.error.code == "bad_index"


def test_numeric_validator_rejects_a_frequency_that_differs_from_its_quote():
    box = make_toolbox()
    run_tool(
        box,
        MEDICATION,
        "propose_field",
        path="medications[0].medicine_name",
        value="Paracetamol",
        evidence_line_ids=["u05"],
        quote="paracetamol",
    )
    r = run_tool(
        box,
        MEDICATION,
        "propose_field",
        path="medications[0].frequency",
        value="twice a day",
        evidence_line_ids=["u05"],
        quote="three times a day",
    )
    assert not r.ok and r.error.code == "validator"
    ok = run_tool(
        box,
        MEDICATION,
        "propose_field",
        path="medications[0].frequency",
        value="3 times a day",
        evidence_line_ids=["u05"],
        quote="three times a day",
    )
    assert ok.ok


def test_invalid_arguments_return_a_structured_error():
    box = make_toolbox()
    r = run_tool(box, INTAKE, "read_lines", from_id="u01")
    assert not r.ok and r.error.code == "invalid_args"


# ---- read tools -------------------------------------------------------------------------------


def test_read_and_search_tools():
    box = make_toolbox()
    r = run_tool(box, INTAKE, "read_lines", from_id="u02", to_id="u04")
    assert [x["id"] for x in r.output["lines"]] == ["u02", "u03", "u04"]
    r = run_tool(box, INTAKE, "search_transcript", query="Paracetamol")
    assert [x["id"] for x in r.output["lines"]] == ["u05"]
    r = run_tool(box, INTAKE, "read_lines", from_id="u02", to_id="zz")
    assert r.error.code == "unknown_line"


def test_formulary_returns_candidates_only_and_never_changes_the_draft():
    box = make_toolbox(formulary=FakeFormulary({"paracetamol"}))
    r = run_tool(box, MEDICATION, "lookup_formulary", name="paracetamol")
    assert r.output["recognised"] and r.output["candidate_only"]
    r = run_tool(box, MEDICATION, "lookup_formulary", name="zorbaxin")
    assert r.output["recognised"] is False
    assert box.draft == {}
    assert [x["recognised"] for x in box.lookups] == [True, False]


# ---- permissions ------------------------------------------------------------------------------


def test_a_tool_outside_the_matrix_is_denied_and_logged():
    box = make_toolbox(formulary=FakeFormulary())
    r = run_tool(box, DIAGNOSIS, "lookup_formulary", name="paracetamol")
    assert not r.ok and r.error.code == "denied"
    assert box.formulary.calls == []  # the tool never ran
    denied = [e for e in box.gate.events if e["outcome"].startswith("denied")]
    assert len(denied) == 1 and denied[0]["agent"] == DIAGNOSIS
    r = run_tool(box, MEDICATION, "get_patient_record")
    assert r.error.code == "denied"


def test_the_supervisor_has_no_tools_and_cannot_write():
    assert TEAM_PERMISSIONS[SUPERVISOR] == frozenset()
    box = make_toolbox()
    r = run_tool(
        box,
        SUPERVISOR,
        "propose_field",
        path="duration",
        value="2 days",
        evidence_line_ids=["u03"],
        quote="since two days",
    )
    assert r.error.code == "denied" and box.draft == {}


def test_matrix_covers_every_tool_and_only_known_tools():
    used = set().union(*TEAM_PERMISSIONS.values())
    assert used == set(TOOL_KINDS)
    assert TEAM_PERMISSIONS[MEDICATION] >= {"lookup_formulary"}
    assert "get_patient_record" in TEAM_PERMISSIONS[INTAKE]
    assert TEAM_PERMISSIONS[SINGLE] == (
        TEAM_PERMISSIONS[INTAKE] | TEAM_PERMISSIONS[MEDICATION] | TEAM_PERMISSIONS[DIAGNOSIS]
    )


def test_no_tool_can_approve_or_write_the_final_prescription():
    names = set(TOOL_KINDS)
    assert not {n for n in names if "approve" in n or "final" in n or "submit" in n}


def test_patient_record_tool_without_a_patient_id_says_so():
    box = make_toolbox(patient_source=lambda pid: {"allergies": ["penicillin"]})
    r = run_tool(box, INTAKE, "get_patient_record")
    assert r.output["found"] is False
    box = make_toolbox(patient_source=lambda pid: {"allergies": ["penicillin"]}, patient_id="p1")
    r = run_tool(box, INTAKE, "get_patient_record")
    assert r.output["found"] and r.output["record"]["allergies"] == ["penicillin"]
    assert r.output["context_only"] is True


# ---- loop controls ------------------------------------------------------------------------------


def test_an_identical_call_is_refused_and_two_idle_steps_end_the_run():
    same = step(act("search_transcript", query="zzz"))
    llm = FakeLLM([same, same, same, same])
    box = make_toolbox()
    out = run_react(agent=INTAKE, prompt="p", llm=llm, toolbox=box, meter=box.meter, max_steps=9)
    assert out.duplicate_calls >= 1
    assert out.ended_by == "no_progress"
    assert out.llm_calls <= 3


def test_bad_json_twice_ends_with_parse_error():
    llm = FakeLLM(["not json", "still not json"])
    box = make_toolbox()
    out = run_react(agent=INTAKE, prompt="p", llm=llm, toolbox=box, meter=box.meter, max_steps=9)
    assert out.ended_by == "parse_error"


def test_tool_budget_stops_in_the_middle_of_a_batch():
    llm = FakeLLM(
        [
            step(
                propose("chief_complaints[0]", "Fever", ["u03"], "fever since two days"),
                propose("chief_complaints[1]", "Fever b", ["u03"], "fever since"),
                finish(),
            )
        ]
    )
    box = make_toolbox(Budget(max_tool_calls=1))
    out = run_react(agent=INTAKE, prompt="p", llm=llm, toolbox=box, meter=box.meter, max_steps=9)
    assert out.ended_by == "budget:max_tool_calls"
    assert list(box.draft) == ["chief_complaints[0]"]


# ---- finish leaves the rest empty and flagged ----------------------------------------------------


def test_unproposed_fields_stay_empty_and_flagged_missing():
    rx = build_prescription(
        {
            "duration": {
                "value": "2 days",
                "evidence": ["u03"],
                "quote": "since two days",
                "flag": None,
            }
        }
    )
    assert rx.duration.value == "2 days"
    for path, f in rx.iter_fields():
        if path != "duration":
            assert f.value is None and f.flag == "missing" and f.evidence == [], path
    assert rx.medications == [] and rx.diagnosis == []


def test_prompt_lists_only_the_tools_of_that_agent():
    text = render_prompt(
        "{{TOOLS}}|{{SECTIONS}}|{{TASK}}", agent=DIAGNOSIS, transcript_text="x", task="t"
    )
    assert "lookup_formulary" not in text and "propose_field" in text
    assert "diagnosis, investigations" in text
