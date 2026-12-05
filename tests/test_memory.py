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
from medscribe.memory import (
    CATALOGUE,
    StyleMemory,
    apply_style,
    condense_transcript,
    edits_needed,
)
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


def test_catalogue_is_a_closed_list_of_formatting_choices():
    assert set(CATALOGUE) == {"frequency_style", "duration_style"}
    assert all(len(values) == 2 for values in CATALOGUE.values())


def test_rules_are_scoped_to_one_doctor(memory):
    memory.add_approved("dr-a", "frequency_style", "abbreviation")
    memory.add_approved("dr-b", "frequency_style", "words")
    assert [r.value for r in memory.list("dr-a")] == ["abbreviation"]
    assert [r.value for r in memory.list("dr-b")] == ["words"]
    assert [r.value for r in memory.approved("dr-a")] == ["abbreviation"]
    assert memory.approved("dr-c") == [] and memory.approved(None) == []


def test_one_rule_per_kind_replaces_the_old_value(memory):
    memory.add_approved("dr-a", "frequency_style", "abbreviation")
    memory.add_approved("dr-a", "frequency_style", "words")
    assert [r.value for r in memory.list("dr-a")] == ["words"]
    for kind, values in CATALOGUE.items():
        memory.add_approved("dr-a", kind, values[0])
    assert len(memory.list("dr-a")) <= len(CATALOGUE)


def test_a_proposal_is_not_used_until_the_doctor_approves(memory):
    rule = memory.propose("dr-a", "frequency_style", "abbreviation")
    assert rule.status == "proposed" and rule.approved_by is None
    assert memory.approved("dr-a") == []
    with pytest.raises(KeyError):
        memory.approve("dr-b", rule.id)  # another doctor cannot approve it
    memory.approve("dr-a", rule.id)
    assert [r.value for r in memory.approved("dr-a")] == ["abbreviation"]


def test_delete_one_and_delete_all(memory):
    first = memory.add_approved("dr-a", "frequency_style", "words")
    memory.add_approved("dr-a", "duration_style", "digits")
    memory.add_approved("dr-b", "duration_style", "words")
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


def _frequency_rx(rx_json: str) -> str:
    payload = json.loads(rx_json)
    medication = payload["medications"][0]
    medication["frequency"].update(
        value="three times a day", quote="three times a day", evidence=["u05"], flag=None
    )
    return json.dumps(payload)


def test_style_is_applied_by_code_after_validation(transcript, rx_json, memory):
    memory.add_approved("dr-a", "frequency_style", "abbreviation")
    graph, llm = _graph(transcript, _frequency_rx(rx_json), memory)
    state = _invoke(graph, transcript, doctor_id="dr-a")
    med = state["review_package"]["prescription"]["medications"][0]
    assert med["frequency"]["value"] == "TDS"
    assert med["frequency"]["evidence"]  # evidence and quote are unchanged
    raw = state["review_package"]["raw_prescription"]["medications"][0]
    assert raw["frequency"]["value"] == "three times a day"  # the model's own value is kept
    assert "TDS" not in llm.calls[0][-1]["content"]  # the model is never asked to restyle


def test_other_doctors_rules_never_apply(transcript, rx_json, memory):
    memory.add_approved("dr-a", "frequency_style", "abbreviation")
    graph, _ = _graph(transcript, _frequency_rx(rx_json), memory)
    state = _invoke(graph, transcript, doctor_id="dr-b")
    med = state["review_package"]["prescription"]["medications"][0]
    assert med["frequency"]["value"] == "three times a day"


def test_memory_off_output_is_unchanged(transcript, rx_json, memory):
    memory.add_approved("dr-a", "frequency_style", "abbreviation")
    on, _ = _graph(transcript, _frequency_rx(rx_json), memory)
    off, _ = _graph(transcript, _frequency_rx(rx_json), None)
    a = _invoke(on, transcript)  # no doctor id
    b = _invoke(off, transcript, doctor_id="dr-a")
    assert a["review_package"]["prescription"] == b["review_package"]["prescription"]


def test_apply_style_rewrites_only_exact_known_wordings(memory):
    from medscribe.schemas import Field, Medication, Prescription

    def med(freq, dur):
        return Medication(
            frequency=Field[str](value=freq, evidence=["u1"], flag=None),
            duration=Field[str](value=dur, evidence=["u1"], flag=None),
        )

    rx = Prescription(
        medications=[
            med("Twice a day", "three days"),
            med("once daily in the morning", "2 weeks"),
            med("BD", "five days"),
        ]
    )
    abbr = memory.add_approved("dr-a", "frequency_style", "abbreviation")
    digits = memory.add_approved("dr-a", "duration_style", "digits")
    out = apply_style(rx, [abbr, digits])
    assert [m.frequency.value for m in out.medications] == ["BD", "once daily in the morning", "BD"]
    assert [m.duration.value for m in out.medications] == ["3 days", "2 weeks", "5 days"]
    words = memory.add_approved("dr-a", "frequency_style", "words")
    back = apply_style(rx, [words])
    assert [m.frequency.value for m in back.medications][2] == "Twice a day"
    proposal = memory.propose("dr-a", "duration_style", "words")
    assert apply_style(rx, [proposal]).medications[0].duration.value == "three days"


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


def test_edits_needed_counts_fields_the_rules_would_change(memory):
    from medscribe.schemas import Field, Medication, Prescription

    def med(freq):
        return Medication(frequency=Field[str](value=freq, evidence=["u1"], flag=None))

    rx = Prescription(medications=[med("twice a day"), med("BD"), Medication()])
    rule = memory.add_approved("dr-a", "frequency_style", "abbreviation")
    assert edits_needed(rx.model_dump(), [rule]) == 1
    assert edits_needed(rx.model_dump(), []) == 0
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
    c.post("/c2/memory", json={"kind": "duration_style", "value": "words"}, headers=_h("dr-a"))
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
        json={"kind": "duration_style", "value": "words", "note": "x"},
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
