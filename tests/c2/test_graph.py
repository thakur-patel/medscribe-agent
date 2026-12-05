from __future__ import annotations

import json

import pytest
from langgraph.checkpoint.memory import MemorySaver

from medscribe.agents import (
    C1Adapter,
    C2Services,
    DeterministicRulesAgent,
    MedicationCandidateAgent,
    PatientHistoryAgent,
    PrescriptionAssemblyAgent,
    create_c2_graph,
)
from medscribe.config import load_config
from medscribe.llm import FakeLLM


class FakeFormulary:
    def search(self, query: str, *, top_k: int = 5) -> list[dict[str, object]]:
        return [
            {
                "source_id": "synthetic-001",
                "name": "Unrelated formulary candidate",
                "combined_score": 1.0,
                "review_required": False,
            }
        ][:top_k]


class FakePatientRecords:
    def get_patient_record(self, patient_id: str) -> dict:
        return {
            "patient_id": patient_id,
            "medication_history": ["Synthetic historical medicine"],
        }


def test_c2_requires_explicit_checkpoint_storage(transcript, rx_json):
    c1_prompt = load_config().prompt("c1_extract").text

    with pytest.raises(ValueError, match="persistent checkpointer"):
        create_c2_graph(_services(rx_json, transcript, c1_prompt), None)


def _rx_with_quotes(rx_json: str, transcript) -> str:
    payload = json.loads(rx_json)

    def add_quotes(value):
        if isinstance(value, dict):
            if "value" in value and "evidence" in value and value["evidence"]:
                value["quote"] = transcript.by_id()[value["evidence"][0]].text
            else:
                for child in value.values():
                    add_quotes(child)
        elif isinstance(value, list):
            for child in value:
                add_quotes(child)

    add_quotes(payload)
    return json.dumps(payload)


def _services(
    rx_json: str,
    transcript,
    prompt: str,
    patient_history_agent: PatientHistoryAgent | None = None,
) -> C2Services:
    return C2Services(
        c1=C1Adapter(
            FakeLLM([_rx_with_quotes(rx_json, transcript)]),
            prompt,
            semantic_verification=False,
        ),
        medication_agent=MedicationCandidateAgent(FakeFormulary()),
        rules_agent=DeterministicRulesAgent(),
        prescription_agent=PrescriptionAssemblyAgent(),
        patient_history_agent=patient_history_agent,
    )


def test_c2_graph_runs_c1_and_returns_review_package(transcript, rx_json, prompt_text):
    c1_prompt = load_config().prompt("c1_extract").text
    graph = create_c2_graph(_services(rx_json, transcript, c1_prompt), MemorySaver())
    state = graph.invoke(
        {
            "request_id": "test-draft",
            "transcript": transcript.model_dump(),
            "approval_required": False,
            "status": "started",
            "errors": [],
        },
        config={"configurable": {"thread_id": "test-draft"}},
    )

    assert state["status"] == "pending_review"
    assert state["review_package"]["status"] == "pending_review"
    assert state["review_package"]["prescription"] == state["prescription"]
    assert state["review_package"]["raw_prescription"] == state["raw_prescription"]
    candidate = state["medication_candidates"][0]
    assert candidate["prescribed_name"] == "Paracetamol"
    assert candidate["candidates"][0]["name"] == "Unrelated formulary candidate"
    assert candidate["candidate_only"] is True
    assert candidate["automatic_substitution"] is False
    assert state["prescription"]["medications"][0]["medicine_name"]["value"] == "Paracetamol"


def test_patient_history_is_separate_context_not_merged(transcript, rx_json):
    c1_prompt = load_config().prompt("c1_extract").text
    history_agent = PatientHistoryAgent(FakePatientRecords())
    graph = create_c2_graph(
        _services(rx_json, transcript, c1_prompt, history_agent),
        MemorySaver(),
    )
    state = graph.invoke(
        {
            "request_id": "history-draft",
            "patient_id": "synthetic-001",
            "transcript": transcript.model_dump(),
            "approval_required": False,
            "status": "started",
            "errors": [],
        },
        config={"configurable": {"thread_id": "history-draft"}},
    )

    assert state["review_package"]["patient_record"]["record"]["medication_history"] == [
        "Synthetic historical medicine"
    ]
    assert state["review_package"]["patient_record"]["auto_merged_into_prescription"] is False
    assert all(
        medication["medicine_name"]["value"] != "Synthetic historical medicine"
        for medication in state["prescription"]["medications"]
    )


def test_failed_c1_extraction_stops_before_review(transcript):
    c1_prompt = load_config().prompt("c1_extract").text
    graph = create_c2_graph(
        C2Services(
            c1=C1Adapter(FakeLLM(["not json", "still not json"]), c1_prompt),
            medication_agent=MedicationCandidateAgent(FakeFormulary()),
            rules_agent=DeterministicRulesAgent(),
            prescription_agent=PrescriptionAssemblyAgent(),
        ),
        MemorySaver(),
    )
    state = graph.invoke(
        {
            "request_id": "failed-draft",
            "transcript": transcript.model_dump(),
            "approval_required": True,
            "status": "started",
            "errors": [],
        },
        config={"configurable": {"thread_id": "failed-draft"}},
    )

    assert state["status"] == "failed"
    assert state["errors"]
    assert "review_package" not in state


def test_doctor_approval_gate_pauses_graph(transcript, rx_json, prompt_text):
    c1_prompt = load_config().prompt("c1_extract").text
    graph = create_c2_graph(_services(rx_json, transcript, c1_prompt), MemorySaver())
    config = {"configurable": {"thread_id": "approval-draft"}}
    state = graph.invoke(
        {
            "request_id": "approval-draft",
            "transcript": transcript.model_dump(),
            "approval_required": True,
            "status": "started",
            "errors": [],
        },
        config=config,
    )

    assert state["status"] == "pending_review"
    assert state["review_package"]["doctor_approval_required"] is True
    assert graph.get_state(config).next == ("doctor_approval_gate",)
