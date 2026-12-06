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
from medscribe.storage import DoctorPrincipal, DraftRepository


class FakeFormulary:
    def search(self, query: str, *, top_k: int = 5) -> list[dict[str, object]]:
        return [{"source_id": "synthetic-1", "name": query, "review_required": False}][:top_k]


class FakeAuthenticator:
    def authenticate(self, access_token: str) -> DoctorPrincipal:
        if access_token == "bad":
            raise AuthenticationError
        if access_token == "nurse":
            return DoctorPrincipal("nurse-1", ("nurse",))
        return DoctorPrincipal("doctor-1", ("doctor",))


class FakeAudioTranscriber:
    def __init__(self, transcript):
        self.transcript = transcript
        self.received = None

    async def transcribe(self, audio, filename, content_type=None):
        self.received = (audio, filename, content_type)
        return self.transcript


class FakeGraph:
    def invoke(self, state, *, config):
        return {
            "status": "pending_review",
            "review_package": {"draft_id": state["request_id"], "prescription": None},
            "prescription": None,
            "rule_findings": [],
        }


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


@pytest.fixture
def api_client(transcript, rx_json):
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
    graph = create_c2_graph(services, MemorySaver())
    return TestClient(create_c2_app(repository, graph, FakeAuthenticator())), repository


def _auth():
    return {"Authorization": "Bearer good"}


def test_c2_requires_verified_doctor_identity(api_client, transcript):
    client, _ = api_client
    no_auth = client.post("/c2/draft", json=transcript.model_dump())
    nurse = client.post(
        "/c2/draft",
        json=transcript.model_dump(),
        headers={"Authorization": "Bearer nurse"},
    )

    assert no_auth.status_code == 401
    assert nurse.status_code == 403


def test_doctor_can_create_submit_approve_once_and_read_audit(api_client, transcript):
    client, _ = api_client
    created = client.post("/c2/draft", json=transcript.model_dump(), headers=_auth())
    assert created.status_code == 200, created.text
    draft = created.json()
    draft_id = draft["id"]
    assert draft["status"] == "pending_review"

    submitted = client.post(
        f"/c2/drafts/{draft_id}/submit",
        json={"expected_version": 1},
        headers=_auth(),
    )
    assert submitted.status_code == 200
    assert submitted.json()["version"] == 2
    assert submitted.json()["data"]["review_package"]["version"] == 2

    approved = client.post(
        f"/c2/drafts/{draft_id}/approve",
        json={
            "expected_version": 2,
            "comments": "Reviewed",
            "expected_hash": submitted.json()["content_hash"],
        },
        headers=_auth(),
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["data"]["review_package"]["status"] == "approved"
    duplicate = client.post(
        f"/c2/drafts/{draft_id}/approve",
        json={"expected_version": 2, "expected_hash": submitted.json()["content_hash"]},
        headers=_auth(),
    )
    assert duplicate.status_code == 409

    audit = client.get(f"/c2/drafts/{draft_id}/audit", headers=_auth())
    assert audit.status_code == 200
    assert [event["action"] for event in audit.json()] == ["created", "submitted", "approved"]


def test_returned_draft_edit_is_revalidated_before_approval(api_client, transcript):
    client, _ = api_client
    created = client.post("/c2/draft", json=transcript.model_dump(), headers=_auth())
    assert created.status_code == 200, created.text
    draft = created.json()
    draft_id = draft["id"]
    returned = client.post(
        f"/c2/drafts/{draft_id}/return",
        json={"expected_version": 1, "comments": "Please review evidence"},
        headers=_auth(),
    )
    assert returned.status_code == 200

    prescription = draft["data"]["review_package"]["prescription"]
    edited = client.post(
        f"/c2/drafts/{draft_id}/edit",
        json={"expected_version": 2, "prescription": prescription},
        headers=_auth(),
    )
    assert edited.status_code == 200
    assert edited.json()["version"] == 3
    assert edited.json()["data"]["review_package"]["version"] == 3
    approved = client.post(
        f"/c2/drafts/{draft_id}/approve",
        json={"expected_version": 3, "expected_hash": edited.json()["content_hash"]},
        headers=_auth(),
    )
    assert approved.status_code == 200


def test_rejected_draft_cannot_be_approved(api_client, transcript):
    client, _ = api_client
    created = client.post("/c2/draft", json=transcript.model_dump(), headers=_auth())
    assert created.status_code == 200, created.text
    draft_id = created.json()["id"]
    rejected = client.post(
        f"/c2/drafts/{draft_id}/reject",
        json={"expected_version": 1, "comments": "Rejected"},
        headers=_auth(),
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    approved = client.post(
        f"/c2/drafts/{draft_id}/approve",
        json={"expected_version": 1, "expected_hash": created.json()["content_hash"]},
        headers=_auth(),
    )
    assert approved.status_code == 409


def test_audio_endpoint_forwards_uploaded_content_type(api_client, transcript):
    _, repository = api_client
    transcriber = FakeAudioTranscriber(transcript)
    client = TestClient(
        create_c2_app(
            repository,
            FakeGraph(),
            FakeAuthenticator(),
            transcriber=transcriber,
        )
    )

    response = client.post(
        "/c2/audio",
        files={"file": ("visit.mp3", b"synthetic audio", "audio/mpeg")},
        headers=_auth(),
    )

    assert response.status_code == 200
    assert transcriber.received == (b"synthetic audio", "visit.mp3", "audio/mpeg")


def test_approve_without_hash_is_rejected_by_the_api(api_client, transcript):
    client, _ = api_client
    created = client.post("/c2/draft", json=transcript.model_dump(), headers=_auth())
    draft_id = created.json()["id"]
    resp = client.post(
        f"/c2/drafts/{draft_id}/approve",
        json={"expected_version": 1},
        headers=_auth(),
    )
    assert resp.status_code == 422


def test_approve_with_stale_hash_is_rejected_by_the_api(api_client, transcript):
    client, _ = api_client
    created = client.post("/c2/draft", json=transcript.model_dump(), headers=_auth())
    draft = created.json()
    draft_id = draft["id"]
    stale = draft["content_hash"]
    client.post(
        f"/c2/drafts/{draft_id}/return",
        json={"expected_version": 1, "comments": "edit"},
        headers=_auth(),
    )
    prescription = draft["data"]["review_package"]["prescription"]
    prescription["advice"] = []
    edited = client.post(
        f"/c2/drafts/{draft_id}/edit",
        json={"expected_version": 2, "prescription": prescription},
        headers=_auth(),
    )
    assert edited.status_code == 200
    assert edited.json()["content_hash"] != stale
    resp = client.post(
        f"/c2/drafts/{draft_id}/approve",
        json={"expected_version": 3, "expected_hash": stale},
        headers=_auth(),
    )
    assert resp.status_code == 409
    ok = client.post(
        f"/c2/drafts/{draft_id}/approve",
        json={"expected_version": 3, "expected_hash": edited.json()["content_hash"]},
        headers=_auth(),
    )
    assert ok.status_code == 200


def test_edit_after_approve_is_rejected_by_the_api(api_client, transcript):
    client, _ = api_client
    draft = client.post("/c2/draft", json=transcript.model_dump(), headers=_auth()).json()
    approved = client.post(
        f"/c2/drafts/{draft['id']}/approve",
        json={"expected_version": 1, "expected_hash": draft["content_hash"]},
        headers=_auth(),
    )
    assert approved.status_code == 200
    edit = client.post(
        f"/c2/drafts/{draft['id']}/edit",
        json={
            "expected_version": 2,
            "prescription": draft["data"]["review_package"]["prescription"],
        },
        headers=_auth(),
    )
    assert edit.status_code == 409
