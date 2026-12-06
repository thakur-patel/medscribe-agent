"""Demo server: streamed workflow events, approval, and audit, with no network or API key."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from medscribe.api.demo import NODE_ORDER, create_demo_app

FIXTURE = Path(__file__).parents[1] / "fixtures" / "transcript_fever.json"
HEADERS = {"Authorization": "Bearer demo"}


def _client(monkeypatch) -> TestClient:
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    return TestClient(create_demo_app(static_dir=None))


def _events(client: TestClient) -> list[dict]:
    body = {"transcript": json.loads(FIXTURE.read_text()), "label": "Fever"}
    events = []
    with client.stream("POST", "/demo/stream", json=body) as resp:
        for line in resp.iter_lines():
            if line.startswith("data:"):
                events.append(json.loads(line[5:]))
    return events


def test_stream_emits_every_node_then_a_draft(monkeypatch):
    events = _events(_client(monkeypatch))
    done = [e["node"] for e in events if e["type"] == "node" and e["status"] in {"done", "waiting"}]
    # The fever sample has nothing for the repair agent to fix, so that step is skipped.
    assert done == [n for n in NODE_ORDER if n != "repair"]
    skipped = [e["node"] for e in events if e["type"] == "node" and e["status"] == "skipped"]
    assert skipped == ["repair"]
    draft = events[-1]
    assert draft["type"] == "draft"
    assert draft["draft"]["status"] == "pending_review"
    rx = draft["draft"]["data"]["review_package"]["prescription"]
    assert rx["medications"][0]["medicine_name"]["value"] == "Paracetamol"
    assert rx["medications"][0]["route"]["flag"] is not None


def test_approve_records_audit_and_lists_draft(monkeypatch):
    client = _client(monkeypatch)
    draft = _events(client)[-1]["draft"]
    approved = client.post(
        f"/c2/drafts/{draft['id']}/approve",
        json={"expected_version": draft["version"], "expected_hash": draft["content_hash"]},
        headers=HEADERS,
    ).json()
    assert approved["status"] == "approved"
    audit = client.get(f"/c2/drafts/{draft['id']}/audit", headers=HEADERS).json()
    assert [a["action"] for a in audit] == ["created", "approved"]
    listed = client.get("/demo/drafts").json()
    assert listed[0]["status"] == "approved"
    assert client.get(f"/demo/drafts/{draft['id']}/html").status_code == 200


def test_invalid_transcript_is_rejected(monkeypatch):
    resp = _client(monkeypatch).post("/demo/stream", json=[{"id": "x"}])
    assert resp.status_code == 422


class _FakeTranscriber:
    """Returns the segment's bytes as its words, so tests can see the order and merging."""

    async def transcribe(self, audio, filename, content_type=None):
        from medscribe.schemas import Line, Transcript

        text = audio.decode()
        if not text.strip():
            raise ValueError("no speech")
        return Transcript(lines=[Line(id="u01", speaker="unclear", text=text)])


def _turns_client(monkeypatch) -> TestClient:
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    return TestClient(create_demo_app(transcriber=_FakeTranscriber(), static_dir=None))


def test_transcribe_turns_uses_given_speakers_and_merges_pauses(monkeypatch):
    client = _turns_client(monkeypatch)
    pieces = [b"How are you", b"Fever for two days", b"Take rest", b"   ", b"Drink water"]
    resp = client.post(
        "/demo/transcribe-turns",
        files=[("segments", (f"s{i}.wav", p, "audio/wav")) for i, p in enumerate(pieces)],
        data={"speakers": ["doctor", "patient", "doctor", "patient", "doctor"]},
    )
    assert resp.status_code == 200
    got = [(line["speaker"], line["text"]) for line in resp.json()["lines"]]
    assert got == [
        ("doctor", "How are you"),
        ("patient", "Fever for two days"),
        ("doctor", "Take rest Drink water"),  # silent patient piece dropped, doctor turns merged
    ]


def test_transcribe_turns_validates_input(monkeypatch):
    client = _turns_client(monkeypatch)
    files = [("segments", ("s.wav", b"hi", "audio/wav"))]
    assert (
        client.post("/demo/transcribe-turns", files=files, data={"speakers": ["nurse"]}).status_code
        == 422
    )
    two = {"speakers": ["doctor", "patient"]}
    assert client.post("/demo/transcribe-turns", files=files, data=two).status_code == 422


def test_empty_key_sections_count_as_flagged(monkeypatch):
    events = _events(_client(monkeypatch))
    extract = next(e for e in events if e.get("node") == "extract" and e["status"] == "done")
    fields = extract["summary"]["fields"]
    # The fever case never mentions allergies or past history, so both are gaps.
    assert fields["gaps"] == 2
    assert fields["flagged"] >= fields["gaps"]


def test_metrics_endpoint_counts_demo_runs(monkeypatch):
    client = _client(monkeypatch)
    _events(client)
    text = client.get("/metrics").text
    assert 'medscribe_runs_total{outcome="ok",pipeline="demo"}' in text
    assert "medscribe_run_latency_seconds_bucket" in text
    assert "medscribe_invented_fields_total" in text
