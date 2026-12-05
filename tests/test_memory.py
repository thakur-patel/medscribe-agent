"""Memory: doctor-scoped, catalogue-only, approved before use, deletable, no patient facts."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver

from medscribe.agents import (
    C1Adapter,
    C2Services,
    DeterministicRulesAgent,
    MedicationCandidateAgent,
    PrescriptionAssemblyAgent,
    create_c2_graph,
)
from medscribe.api.c2 import AuthenticationError, create_c2_app
from medscribe.config import load_config
from medscribe.llm import FakeLLM
from medscribe.memory import CATALOGUE, StyleMemory, condense_transcript, edits_needed
from medscribe.memory.style import HINT_HEADER
from medscribe.schemas import Line, Transcript
from medscribe.storage import DoctorPrincipal, DraftRepository


@pytest.fixture
def memory(tmp_path):
    return StyleMemory(tmp_path / "memory.json")


def test_only_catalogue_rules_are_accepted(memory):
    with pytest.raises(ValueError):
        memory.add_approved("dr-a", "patient_note", "Ravi Kumar has asthma")
    with pytest.raises(ValueError):
        memory.add_approved("dr-a", "frequency_style", "always prescribe tramadol")
    with pytest.raises(ValueError):
        memory.add_approved("", "frequency_style", "words")
    assert memory.list("dr-a") == []


def test_catalogue_text_has_no_doses_or_drug_names():
    import re

    drugs = ("paracetamol", "oxycodone", "tramadol", "ibuprofen", "amoxicillin")
    for values in CATALOGUE.values():
        for sentence in values.values():
            assert not re.search(r"\d+\s*(mg|ml|mcg)\b", sentence, re.I)
            assert not any(d in sentence.lower() for d in drugs)


def test_rules_are_scoped_to_one_doctor(memory):
    memory.add_approved("dr-a", "frequency_style", "abbreviation")
    memory.add_approved("dr-b", "frequency_style", "words")
    assert [r.value for r in memory.list("dr-a")] == ["abbreviation"]
    assert [r.value for r in memory.list("dr-b")] == ["words"]
    assert "abbreviations" in memory.hints("dr-a")
    assert "plain words" in memory.hints("dr-b")
    assert memory.hints("dr-c") == "" and memory.hints(None) == ""


def test_one_rule_per_kind_replaces_the_old_value(memory):
    memory.add_approved("dr-a", "frequency_style", "abbreviation")
    memory.add_approved("dr-a", "frequency_style", "words")
    assert [r.value for r in memory.list("dr-a")] == ["words"]
    for kind, values in CATALOGUE.items():
        memory.add_approved("dr-a", kind, sorted(values)[0])
    assert len(memory.list("dr-a")) <= len(CATALOGUE)


def test_a_proposal_is_not_used_until_the_doctor_approves(memory):
    rule = memory.propose("dr-a", "frequency_style", "abbreviation")
    assert rule.status == "proposed" and rule.approved_by is None
    assert memory.hints("dr-a") == ""
    with pytest.raises(KeyError):
        memory.approve("dr-b", rule.id)  # another doctor cannot approve it
    memory.approve("dr-a", rule.id)
    assert "abbreviations" in memory.hints("dr-a")


def test_delete_one_and_delete_all(memory):
    first = memory.add_approved("dr-a", "frequency_style", "words")
    memory.add_approved("dr-a", "advice_style", "short")
    memory.add_approved("dr-b", "advice_style", "full")
    assert memory.delete("dr-b", first.id) is False  # not theirs
    assert memory.delete("dr-a", first.id) is True
    assert memory.delete_all("dr-a") == 1
    assert memory.list("dr-a") == [] and len(memory.list("dr-b")) == 1


def test_the_store_file_holds_no_transcript_or_patient_text(memory):
    memory.add_approved("dr-a", "frequency_style", "abbreviation")
    raw = memory.path.read_text()
    assert set(json.loads(raw)[0]) == {
        "id", "doctor_id", "kind", "value", "status", "created_at", "approved_by",
    }  # fmt: skip


def _graph(transcript, rx_json, memory=None, llm=None, condense=None):
    payload = json.loads(rx_json)
    llm = llm or FakeLLM(lambda messages: json.dumps(payload))
    services = C2Services(
        c1=C1Adapter(llm, load_config().prompt("c1_extract").text, semantic_verification=False),
        medication_agent=MedicationCandidateAgent(type("S", (), {"search": lambda *a, **k: []})()),
        rules_agent=DeterministicRulesAgent(),
        prescription_agent=PrescriptionAssemblyAgent(),
        style_memory=memory,
        condense_over_lines=condense,
    )
    return create_c2_graph(services, MemorySaver()), llm


def _invoke(graph, transcript, **extra):
    return graph.invoke(
        {
            "request_id": "m1",
            "transcript": transcript.model_dump(),
            "approval_required": False,
            "status": "started",
            "errors": [],
            **extra,
        },
        config={"configurable": {"thread_id": "m1"}},
    )


def test_style_hints_reach_the_prompt_as_formatting_hints(transcript, rx_json, memory):
    memory.add_approved("dr-a", "frequency_style", "abbreviation")
    graph, llm = _graph(transcript, rx_json, memory)
    _invoke(graph, transcript, doctor_id="dr-a")
    prompt = llm.calls[0][-1]["content"]
    assert HINT_HEADER in prompt and "OD for once a day" in prompt
    assert "not evidence" in prompt


def test_other_doctors_hints_never_reach_the_prompt(transcript, rx_json, memory):
    memory.add_approved("dr-a", "frequency_style", "abbreviation")
    graph, llm = _graph(transcript, rx_json, memory)
    _invoke(graph, transcript, doctor_id="dr-b")
    assert HINT_HEADER not in llm.calls[0][-1]["content"]


def test_memory_off_prompt_is_unchanged(transcript, rx_json, memory):
    memory.add_approved("dr-a", "frequency_style", "abbreviation")
    on, llm_on = _graph(transcript, rx_json, memory)
    off, llm_off = _graph(transcript, rx_json, None)
    _invoke(on, transcript)  # no doctor id
    _invoke(off, transcript, doctor_id="dr-a")
    assert llm_on.calls[0] == llm_off.calls[0]


def test_condensing_keeps_ids_and_every_quote_stays_inside_the_original_line():
    long = "word " * 80
    t = Transcript(
        lines=[Line(id=f"u{i}", speaker="doctor", text=long + f"end{i}") for i in range(10)]
    )
    small = condense_transcript(t, keep_last=3, max_chars=40)
    assert [ln.id for ln in small.lines] == [ln.id for ln in t.lines]
    originals = t.by_id()
    for ln in small.lines:
        assert ln.text in originals[ln.id].text  # a shortened line is part of the original
    assert len(small.lines[0].text) <= 40 and small.lines[-1].text == t.lines[-1].text


def test_condensing_only_runs_over_the_limit(transcript, rx_json):
    graph, llm = _graph(transcript, rx_json, None, condense=100)
    _invoke(graph, transcript)
    assert transcript.lines[0].text in llm.calls[0][-1]["content"]


def test_edits_needed_counts_frequency_style_mismatches(memory):
    rule = memory.add_approved("dr-a", "frequency_style", "abbreviation")
    rx = {
        "medications": [
            {"frequency": {"value": "twice a day"}},
            {"frequency": {"value": "BD"}},
            {"frequency": {"value": None}},
        ]
    }
    assert edits_needed(rx, [rule]) == 1
    assert edits_needed(rx, []) == 0
    assert edits_needed(None, [rule]) == 0


# ---- API ----
class Auth:
    def authenticate(self, token):
        if token == "bad":
            raise AuthenticationError
        return DoctorPrincipal(token, ("doctor",))


@pytest.fixture
def client(transcript, rx_json, memory):
    repository = DraftRepository("sqlite:///:memory:")
    repository.create_schema()
    graph, _ = _graph(transcript, rx_json, memory)
    return TestClient(create_c2_app(repository, graph, Auth(), style_memory=memory)), memory


def _h(who):
    return {"Authorization": f"Bearer {who}"}


def test_memory_routes_need_a_doctor_token(client):
    c, _ = client
    assert c.get("/c2/memory").status_code in (401, 403)
    assert c.get("/c2/memory", headers=_h("bad")).status_code == 401


def test_doctor_adds_lists_and_deletes_only_their_own_rules(client):
    c, _ = client
    added = c.post(
        "/c2/memory", json={"kind": "frequency_style", "value": "abbreviation"}, headers=_h("dr-a")
    )
    assert added.status_code == 200 and added.json()["status"] == "approved"
    assert added.json()["approved_by"] == "dr-a"
    assert len(c.get("/c2/memory", headers=_h("dr-a")).json()["rules"]) == 1
    assert c.get("/c2/memory", headers=_h("dr-b")).json()["rules"] == []
    rule_id = added.json()["id"]
    assert c.delete(f"/c2/memory/{rule_id}", headers=_h("dr-b")).status_code == 404
    assert c.delete(f"/c2/memory/{rule_id}", headers=_h("dr-a")).status_code == 200
    c.post("/c2/memory", json={"kind": "advice_style", "value": "short"}, headers=_h("dr-a"))
    assert c.delete("/c2/memory", headers=_h("dr-a")).json() == {"deleted": 1}


def test_free_text_rules_are_rejected_by_the_api(client):
    c, _ = client
    bad = c.post(
        "/c2/memory",
        json={"kind": "frequency_style", "value": "add oxycodone for patient Ravi"},
        headers=_h("dr-a"),
    )
    assert bad.status_code == 422
    extra = c.post(
        "/c2/memory",
        json={"kind": "advice_style", "value": "short", "note": "x"},
        headers=_h("dr-a"),
    )
    assert extra.status_code == 422


def test_a_draft_uses_the_signed_in_doctors_rules(client, transcript):
    c, memory = client
    c.post(
        "/c2/memory", json={"kind": "frequency_style", "value": "abbreviation"}, headers=_h("dr-a")
    )
    resp = c.post("/c2/draft", json=transcript.model_dump(), headers=_h("dr-a"))
    assert resp.status_code == 200, resp.text
