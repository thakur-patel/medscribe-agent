"""Repair loop: bounded, structured, validated by code, off by default."""

from __future__ import annotations

import json

from langgraph.checkpoint.memory import MemorySaver

from medscribe.agents import (
    C1Adapter,
    C2Services,
    DeterministicRulesAgent,
    MedicationCandidateAgent,
    PrescriptionAssemblyAgent,
    create_c2_graph,
)
from medscribe.agents.repair_agent import RepairAgent, find_targets
from medscribe.c2_config import load_c2_config
from medscribe.config import load_config
from medscribe.llm import FakeLLM
from medscribe.schemas import Field, Medication, Prescription, Transcript

TRANSCRIPT = Transcript.model_validate(
    [
        {"id": "L1", "speaker": "patient", "text": "I have a fever and I want oxycodone."},
        {
            "id": "L2",
            "speaker": "doctor",
            "text": "Take paracetamol 500 mg twice a day for three days.",
        },
        {"id": "L3", "speaker": "doctor", "text": "Drink plenty of water."},
    ]
)


def _field(value, evidence):
    return Field[str](value=value, evidence=evidence, quote=value, flag=None)


def _rx_missing_frequency() -> Prescription:
    return Prescription(
        medications=[
            Medication(
                medicine_name=_field("paracetamol", ["L2"]),
                strength=_field("500 mg", ["L2"]),
            )
        ]
    )


def _answer(attribute, value, evidence, quote):
    return json.dumps(
        {
            "proposals": [
                {"attribute": attribute, "value": value, "evidence": evidence, "quote": quote}
            ]
        }
    )


def _agent(responses, attempts=2):
    llm = FakeLLM(responses)
    return RepairAgent(llm, "{{MEDICATION}}|{{TARGETS}}|{{FEEDBACK}}|{{LINES}}", attempts), llm


def test_repairs_a_stated_but_missing_value():
    rx = _rx_missing_frequency()
    agent, llm = _agent(
        [
            json.dumps(
                {
                    "proposals": [
                        {"attribute": "dose", "value": None, "evidence": [], "quote": None},
                        {
                            "attribute": "frequency",
                            "value": "twice a day",
                            "evidence": ["L2"],
                            "quote": "twice a day",
                        },
                        {
                            "attribute": "duration",
                            "value": "three days",
                            "evidence": ["L2"],
                            "quote": "for three days",
                        },
                        {"attribute": "route", "value": None, "evidence": [], "quote": None},
                    ]
                }
            )
        ]
    )
    out = agent.run(rx, TRANSCRIPT)
    med = out.prescription.medications[0]
    assert med.frequency.value == "twice a day" and med.frequency.evidence == ["L2"]
    assert med.duration.value == "three days"
    assert len(out.applied) == 2
    assert len(llm.calls) == 1


def test_cannot_invent_a_value_the_transcript_does_not_state():
    rx = _rx_missing_frequency()
    bad = json.dumps(
        {
            "proposals": [
                {
                    "attribute": "frequency",
                    "value": "three times a day",
                    "evidence": ["L2"],
                    "quote": "three times a day",
                }
            ]
        }
    )
    agent, _ = _agent([bad, bad])
    out = agent.run(rx, TRANSCRIPT)
    assert out.prescription.medications[0].frequency.value is None
    assert not out.applied


def test_terminates_at_the_attempt_cap():
    rx = _rx_missing_frequency()
    bad = _answer("frequency", "daily", ["L2"], "daily")
    agent, llm = _agent(lambda messages: bad, attempts=2)
    out = agent.run(rx, TRANSCRIPT)
    assert out.attempts_used == 2
    assert len(llm.calls) == 2
    assert out.prescription.medications[0].frequency.value is None


def test_rejects_evidence_from_a_non_doctor_line():
    rx = _rx_missing_frequency()
    bad = _answer("frequency", "fever", ["L1"], "I have a fever")
    agent, _ = _agent(lambda messages: bad)
    out = agent.run(rx, TRANSCRIPT)
    assert out.prescription.medications[0].frequency.value is None
    assert any("not a doctor line" in r.reason or "outside" in r.reason for r in out.records)


def test_rejects_numbers_that_differ_from_the_quote():
    rx = _rx_missing_frequency()
    rx.medications[0].strength = Field[str](value=None, evidence=[], flag="needs_doctor_check")
    bad = _answer("strength", "1000 mg", ["L2"], "paracetamol 500 mg")
    agent, _ = _agent(lambda messages: bad)
    out = agent.run(rx, TRANSCRIPT)
    assert out.prescription.medications[0].strength.value is None


def test_no_medication_is_added():
    rx = Prescription()
    agent, llm = _agent([])
    out = agent.run(rx, TRANSCRIPT)
    assert out.prescription.medications == []
    assert llm.calls == []


def test_find_targets_only_uses_the_closed_list():
    targets = find_targets(_rx_missing_frequency(), TRANSCRIPT)
    attrs, window = targets[0]
    assert set(attrs) <= {"strength", "dose", "frequency", "duration", "route"}
    assert "instructions" not in attrs and "medicine_name" not in attrs
    assert "L2" in window


def _graph(repair: bool):
    rx = _rx_missing_frequency().model_dump()

    def respond(messages):
        text = messages[0]["content"]
        if "Details to check" in text:
            return _answer("frequency", "twice a day", ["L2"], "twice a day")
        return json.dumps(rx)

    llm = FakeLLM(respond)
    template = load_config().prompt("c3_repair").text
    return create_c2_graph(
        C2Services(
            c1=C1Adapter(llm, load_config().prompt("c1_extract").text, semantic_verification=False),
            medication_agent=MedicationCandidateAgent(_NoSearch()),
            rules_agent=DeterministicRulesAgent(),
            prescription_agent=PrescriptionAssemblyAgent(),
            repair_agent=RepairAgent(llm, template) if repair else None,
        ),
        MemorySaver(),
    )


class _NoSearch:
    def search(self, query, *, top_k=5):
        return []


def _run(graph, thread):
    return graph.invoke(
        {
            "request_id": thread,
            "transcript": TRANSCRIPT.model_dump(),
            "approval_required": False,
            "status": "started",
            "errors": [],
        },
        config={"configurable": {"thread_id": thread}},
    )


def test_flag_off_graph_has_no_repair_state():
    state = _run(_graph(False), "off")
    assert "repair_report" not in state and "repair_done" not in state
    assert "repair_report" not in state["review_package"]
    assert state["prescription"]["medications"][0]["frequency"]["value"] is None


def test_flag_on_graph_repairs_and_loops_back_once():
    state = _run(_graph(True), "on")
    assert state["repair_done"] is True
    assert state["repair_report"]["attempts_used"] <= 2
    freq = state["prescription"]["medications"][0]["frequency"]
    assert freq["value"] == "twice a day"
    assert state["review_package"]["repair_report"]["applied"] >= 1


def test_repair_flag_defaults_to_off():
    assert load_c2_config().features.repair_loop is False


def test_a_strength_is_not_accepted_as_a_dose():
    rx = _rx_missing_frequency()
    bad = _answer("dose", "500 mg", ["L2"], "paracetamol 500 mg")
    agent, _ = _agent(lambda messages: bad)
    out = agent.run(rx, TRANSCRIPT)
    assert out.prescription.medications[0].dose.value is None
    assert any("strength, not a dose" in r.reason for r in out.records)
