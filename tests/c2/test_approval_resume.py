"""A doctor's decision resumes the LangGraph thread. Offline: FakeLLM, no model, no network."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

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
from medscribe.guardrails.approval import content_hash
from medscribe.llm import FakeLLM
from medscribe.storage import DoctorPrincipal, DraftRepository
from tests.c2.test_api import FakeFormulary, _rx_with_quotes


class _Auth:
    def authenticate(self, access_token: str) -> DoctorPrincipal:
        if access_token == "bad":
            raise AuthenticationError
        if access_token == "nurse":
            return DoctorPrincipal("nurse-1", ("nurse",))
        if access_token == "agent":
            return DoctorPrincipal("agent-1", ("agent",))
        return DoctorPrincipal("doctor-1", ("doctor",))


DOCTOR = {"Authorization": "Bearer good"}
GATE = ("doctor_approval_gate",)


def _build(transcript, rx_json, checkpointer):
    repository = DraftRepository("sqlite:///:memory:")
    repository.create_schema()
    c1 = C1Adapter(
        FakeLLM([_rx_with_quotes(rx_json, transcript)]),
        load_config().prompt("c1_extract").text,
        semantic_verification=False,
    )
    services = C2Services(
        c1,
        MedicationCandidateAgent(FakeFormulary()),
        DeterministicRulesAgent(),
        PrescriptionAssemblyAgent(),
    )
    graph = create_c2_graph(services, checkpointer)
    return TestClient(create_c2_app(repository, graph, _Auth())), repository, graph


@pytest.fixture(params=["memory", "sqlite"])
def env(request, transcript, rx_json):
    if request.param == "memory":
        saver, conn = MemorySaver(), None
    else:
        conn = sqlite3.connect(":memory:", check_same_thread=False)
        saver = SqliteSaver(conn)
    client, repository, graph = _build(transcript, rx_json, saver)
    yield client, repository, graph
    if conn is not None:
        conn.close()


def _new_draft(client, transcript):
    created = client.post("/c2/draft", json=transcript.model_dump(), headers=DOCTOR)
    assert created.status_code == 200, created.text
    return created.json()


def _state(graph, draft_id):
    snap = graph.get_state({"configurable": {"thread_id": draft_id}})
    return snap.values.get("status"), tuple(snap.next), snap.values.get("approval_decision")


def _approve(client, draft, **override):
    body = {"expected_version": draft["version"], "expected_hash": draft["content_hash"]}
    return client.post(
        f"/c2/drafts/{draft['id']}/approve", json={**body, **override}, headers=DOCTOR
    )


def _edit_after_return(client, draft):
    """Return the draft for edits, then save an edit that removes the last advice item."""
    did = draft["id"]
    returned = client.post(
        f"/c2/drafts/{did}/return",
        json={"expected_version": draft["version"], "comments": "fix"},
        headers=DOCTOR,
    )
    assert returned.status_code == 200, returned.text
    rx = draft["data"]["review_package"]["prescription"]
    rx["advice"] = rx["advice"][:-1]
    edited = client.post(
        f"/c2/drafts/{did}/edit",
        json={"expected_version": returned.json()["version"], "prescription": rx},
        headers=DOCTOR,
    )
    assert edited.status_code == 200, edited.text
    return edited.json()


def test_graph_waits_at_the_gate_before_any_decision(env, transcript):
    client, _, graph = env
    draft = _new_draft(client, transcript)
    assert _state(graph, draft["id"]) == ("pending_review", GATE, None)


def test_approve_resumes_the_graph_and_it_ends_approved(env, transcript):
    client, _, graph = env
    draft = _new_draft(client, transcript)
    response = _approve(client, draft)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"
    assert response.json()["workflow"] == {"status": "approved", "waiting_at": []}
    status, nxt, decision = _state(graph, draft["id"])
    assert (status, nxt) == ("approved", ())
    assert decision["doctor"] == "doctor-1"
    assert decision["content_hash"] == draft["content_hash"]
    workflow = client.get(f"/c2/drafts/{draft['id']}/workflow", headers=DOCTOR).json()
    assert workflow["status"] == "approved" and workflow["waiting_at"] == []


def test_reject_resumes_the_graph_and_it_ends_rejected(env, transcript):
    client, _, graph = env
    draft = _new_draft(client, transcript)
    response = client.post(
        f"/c2/drafts/{draft['id']}/reject",
        json={"expected_version": draft["version"], "comments": "wrong patient"},
        headers=DOCTOR,
    )
    assert response.status_code == 200, response.text
    assert response.json()["workflow"]["status"] == "rejected"
    status, nxt, decision = _state(graph, draft["id"])
    assert (status, nxt) == ("rejected", ())
    assert decision["comments"] == "wrong patient"


def test_return_ends_the_graph_run_in_returned_for_edits(env, transcript):
    client, _, graph = env
    draft = _new_draft(client, transcript)
    did = draft["id"]
    returned = client.post(
        f"/c2/drafts/{did}/return",
        json={"expected_version": draft["version"]},
        headers=DOCTOR,
    )
    assert returned.status_code == 200
    assert returned.json()["workflow"]["status"] == "returned_for_edits"
    assert _state(graph, did)[:2] == ("returned_for_edits", ())


def test_edit_updates_the_graph_copy_and_the_new_hash_approves(env, transcript):
    client, _, graph = env
    draft = _new_draft(client, transcript)
    edited = _edit_after_return(client, draft)
    did = draft["id"]
    status, nxt, _ = _state(graph, did)
    assert (status, nxt) == ("pending_review", GATE)
    held = graph.get_state({"configurable": {"thread_id": did}}).values["review_package"]
    assert content_hash(did, held["prescription"]) == edited["content_hash"]
    assert edited["content_hash"] != draft["content_hash"]
    ok = _approve(client, edited)
    assert ok.status_code == 200, ok.text
    assert _state(graph, did)[:2] == ("approved", ())


def test_stale_hash_is_refused_and_the_graph_keeps_waiting(env, transcript):
    client, _, graph = env
    draft = _new_draft(client, transcript)
    for bad in ("0" * 64, ""):
        refused = _approve(client, draft, expected_hash=bad)
        assert refused.status_code == 409
    assert _state(graph, draft["id"]) == ("pending_review", GATE, None)
    assert client.get(f"/c2/drafts/{draft['id']}", headers=DOCTOR).json()["status"] == (
        "pending_review"
    )


def test_edit_then_approve_with_the_old_hash_is_refused(env, transcript):
    client, _, graph = env
    draft = _new_draft(client, transcript)
    edited = _edit_after_return(client, draft)
    stale = _approve(
        client, edited, expected_hash=draft["content_hash"]
    )  # the hash of what the doctor saw before the edit
    assert stale.status_code == 409
    assert _state(graph, draft["id"])[:2] == ("pending_review", GATE)


def test_the_graph_itself_refuses_an_approval_for_other_content(env, transcript):
    """Defence in depth: even a direct resume with a wrong hash does not complete the graph."""
    client, _, graph = env
    draft = _new_draft(client, transcript)
    config = {"configurable": {"thread_id": draft["id"]}}
    graph.invoke(
        Command(resume={"status": "approved", "doctor": "d", "content_hash": "0" * 64}),
        config=config,
    )
    assert _state(graph, draft["id"])[:2] == ("pending_review", GATE)
    # the refusal did not poison the thread: a correct decision still works afterwards
    ok = _approve(client, draft)
    assert ok.status_code == 200 and _state(graph, draft["id"])[:2] == ("approved", ())


@pytest.mark.parametrize(
    "decision",
    [
        {"status": "approved", "content_hash": "x"},  # no doctor
        {"status": "maybe", "doctor": "d"},  # unknown status
    ],
)
def test_the_gate_refuses_malformed_decisions(env, transcript, decision):
    client, _, graph = env
    draft = _new_draft(client, transcript)
    graph.invoke(Command(resume=decision), config={"configurable": {"thread_id": draft["id"]}})
    assert _state(graph, draft["id"])[:2] == ("pending_review", GATE)


def test_double_approve_is_refused_and_the_graph_is_not_resumed_twice(env, transcript):
    client, repository, graph = env
    draft = _new_draft(client, transcript)
    assert _approve(client, draft).status_code == 200
    again = _approve(client, draft)
    assert again.status_code == 409
    actions = [e["action"] for e in repository.list_audit(draft["id"])]
    assert actions.count("approved") == 1
    assert _state(graph, draft["id"])[:2] == ("approved", ())


def test_decision_on_a_draft_without_a_graph_thread_is_a_clear_409(transcript, rx_json):
    client, repository, graph = _build(transcript, rx_json, MemorySaver())
    repository.create_draft(
        "orphan", {"transcript": transcript.model_dump(), "review_package": {"prescription": {}}}
    )
    stored = repository.get_draft("orphan")
    refused = _approve(client, stored)
    assert refused.status_code == 409
    assert "no workflow thread" in refused.json()["detail"]
    assert repository.get_draft("orphan")["status"] == "pending_review"  # nothing was written


def test_decision_on_an_unknown_draft_is_404(env):
    client, _, _ = env
    gone = client.post(
        "/c2/drafts/nope/approve",
        json={"expected_version": 1, "expected_hash": "a"},
        headers=DOCTOR,
    )
    assert gone.status_code == 404


def test_reject_after_return_reopens_the_ended_graph(env, transcript):
    client, _, graph = env
    draft = _new_draft(client, transcript)
    did = draft["id"]
    returned = client.post(
        f"/c2/drafts/{did}/return", json={"expected_version": draft["version"]}, headers=DOCTOR
    ).json()
    assert _state(graph, did)[:2] == ("returned_for_edits", ())
    rejected = client.post(
        f"/c2/drafts/{did}/reject",
        json={"expected_version": returned["version"]},
        headers=DOCTOR,
    )
    assert rejected.status_code == 200, rejected.text
    assert _state(graph, did)[:2] == ("rejected", ())


@pytest.mark.parametrize("who", ["bad", "nurse", "agent"])
def test_only_a_verified_doctor_can_decide_and_the_graph_stays_put(env, transcript, who):
    client, _, graph = env
    draft = _new_draft(client, transcript)
    headers = {"Authorization": f"Bearer {who}"}
    body = {"expected_version": draft["version"], "expected_hash": draft["content_hash"]}
    for action, payload in (
        ("approve", body),
        ("reject", {"expected_version": draft["version"]}),
        ("return", {"expected_version": draft["version"]}),
    ):
        response = client.post(f"/c2/drafts/{draft['id']}/{action}", json=payload, headers=headers)
        assert response.status_code in (401, 403), (action, response.status_code)
    assert _state(graph, draft["id"]) == ("pending_review", GATE, None)


def test_no_graph_node_can_approve_without_a_decision(env, transcript):
    """Running the graph again with no resume value never moves it past the gate."""
    client, _, graph = env
    draft = _new_draft(client, transcript)
    graph.invoke(None, config={"configurable": {"thread_id": draft["id"]}})
    assert _state(graph, draft["id"]) == ("pending_review", GATE, None)


def test_workflow_failure_after_the_store_accepted_is_a_502_with_an_audit_row(
    env, transcript, monkeypatch
):
    client, repository, graph = env
    draft = _new_draft(client, transcript)

    def boom(*args, **kwargs):
        raise RuntimeError("checkpoint store down")

    monkeypatch.setattr(graph, "invoke", boom)
    response = _approve(client, draft)
    assert response.status_code == 502
    assert "recorded" in response.json()["detail"]
    actions = [e["action"] for e in repository.list_audit(draft["id"])]
    assert actions[-1] == "workflow_resume_failed"


def test_demo_server_approval_also_resumes_its_graph(monkeypatch):
    """The demo app mounts the same router, so its approve route resumes its own graph."""
    import json
    from pathlib import Path

    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    from medscribe.api.demo import create_demo_app

    client = TestClient(create_demo_app(static_dir=None))
    fixture = Path(__file__).parents[1] / "fixtures" / "transcript_fever.json"
    draft = None
    with client.stream(
        "POST", "/demo/stream", json={"transcript": json.loads(fixture.read_text())}
    ) as resp:
        for line in resp.iter_lines():
            if line.startswith("data:"):
                event = json.loads(line[5:])
                if event.get("type") == "draft":
                    draft = event["draft"]
    assert draft is not None
    headers = {"Authorization": "Bearer demo"}
    before = client.get(f"/c2/drafts/{draft['id']}/workflow", headers=headers).json()
    assert before["waiting_at"] == ["doctor_approval_gate"]
    approved = client.post(
        f"/c2/drafts/{draft['id']}/approve",
        json={"expected_version": draft["version"], "expected_hash": draft["content_hash"]},
        headers=headers,
    )
    assert approved.status_code == 200, approved.text
    after = client.get(f"/c2/drafts/{draft['id']}/workflow", headers=headers).json()
    assert after["status"] == "approved" and after["waiting_at"] == []
    assert after["approval_decision"]["content_hash"] == draft["content_hash"]
