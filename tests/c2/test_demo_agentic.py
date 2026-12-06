"""The demo stream shows the agentic workflow: repair loop, guardrails, tool hooks, scenarios.

No test calls a model. The offline demo answers from scripted files, and every check after the
scripted text (post-check, validators, repair rules) runs for real.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver

from medscribe.agents import C2Services, create_c2_graph
from medscribe.agents.repair_agent import RepairAgent
from medscribe.api.demo import NODE_ORDER, create_demo_app, graph_edges
from medscribe.api.demo_offline import (
    FALLBACK_ID,
    SCENARIO_DIR,
    fingerprint,
    load_scenarios,
    match_scenario,
)
from medscribe.config import REPO_ROOT
from medscribe.llm import FakeLLM
from medscribe.pipeline.post_check import post_check
from medscribe.schemas import Prescription, Transcript

SAMPLES = REPO_ROOT / "web" / "public" / "samples"
FEVER = Path(__file__).parents[1] / "fixtures" / "transcript_fever.json"
HEADERS = {"Authorization": "Bearer demo"}


def _lines(name: str) -> list[dict]:
    raw = json.loads((SAMPLES / f"{name}.json").read_text())
    return [{k: line[k] for k in ("id", "speaker", "text")} for line in raw]


@pytest.fixture()
def client(monkeypatch) -> TestClient:
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.delenv("MEDSCRIBE_DEMO_AGENTIC", raising=False)
    return TestClient(create_demo_app(static_dir=None))


def _run(client: TestClient, lines: list[dict]) -> list[dict]:
    events = []
    with client.stream("POST", "/demo/stream", json={"transcript": {"lines": lines}}) as resp:
        for line in resp.iter_lines():
            if line.startswith("data:"):
                events.append(json.loads(line[5:]))
    return events


def _nodes(events: list[dict], node: str) -> list[dict]:
    return [e for e in events if e["type"] == "node" and e["node"] == node]


def test_followup_shows_the_repair_loop(client):
    events = _run(client, _lines("price-of-development-followup"))
    start = events[0]
    assert start["type"] == "start" and start["nodes"] == NODE_ORDER
    assert start["scenario"] == {
        "id": "price-of-development-followup",
        "title": start["scenario"]["title"],
        "matched": True,
    }
    rules = [(e["status"], e["iteration"]) for e in _nodes(events, "validate_rules")]
    assert rules == [("running", 1), ("done", 1), ("running", 2), ("done", 2)]
    repair = _nodes(events, "repair")
    assert [e["status"] for e in repair] == ["running", "done"]
    assert repair[-1]["summary"]["applied"] == 3
    # Order on the wire: rules, repair, rules again, then assemble.
    names = [e["node"] for e in events if e["type"] == "node" and e["status"] == "done"]
    assert names.index("repair") < len(names) - 1 - names[::-1].index("validate_rules")


def test_followup_draft_carries_reports_and_repaired_fields(client):
    events = _run(client, _lines("price-of-development-followup"))
    package = events[-1]["draft"]["data"]["review_package"]
    assert events[-1]["type"] == "draft"
    assert package["repair_report"]["applied"] == 3
    assert package["guardrail_report"]["injection_flagged"] is False
    med = package["prescription"]["medications"][0]
    assert med["medicine_name"]["value"] == "Cetirizine"
    assert (med["dose"]["value"], med["frequency"]["value"], med["duration"]["value"]) == (
        "one tablet",
        "once at night",
        "five days",
    )
    # Each repaired field cites a doctor line and keeps its quote.
    for attr in ("dose", "frequency", "duration"):
        assert med[attr]["evidence"] == ["u08"] and med[attr]["quote"]
    extract = next(e for e in _nodes(events, "extract") if e["status"] == "done")
    assert extract["summary"]["dropped"] == 0
    assert extract["summary"]["guardrails"]["enabled"] is True


def test_original_sample_skips_repair_and_invents_nothing(client):
    events = _run(client, _lines("price-of-development"))
    repair = _nodes(events, "repair")
    assert [e["status"] for e in repair] == ["skipped"]
    assert repair[0]["summary"]["reason"] == "No medication on this draft"
    package = events[-1]["draft"]["data"]["review_package"]
    rx = package["prescription"]
    assert rx["medications"] == [] and rx["diagnosis"] == [] and rx["advice"] == []
    assert rx["examination_findings"] == []
    for key in ("name", "age", "gender"):
        assert rx["patient_details"][key]["value"] is None
        assert rx["patient_details"][key]["flag"] == "missing"
    assert "repair_report" not in package
    extract = next(e for e in _nodes(events, "extract") if e["status"] == "done")
    assert extract["summary"]["dropped"] == 0
    assert any(
        "construction" in f["value"]
        for f in rx["personal_history"] + [rx["history_of_present_illness"]]
    )
    # Every filled field still cites existing lines.
    ids = {line["id"] for line in _lines("price-of-development")}
    for field in [rx["history_of_present_illness"], *rx["chief_complaints"]]:
        assert field["evidence"] and set(field["evidence"]) <= ids


def test_start_edges_match_the_compiled_graph(client):
    events = _run(client, _lines("price-of-development"))
    edges = events[0]["edges"]
    services = C2Services(None, None, None, None)  # type: ignore[arg-type]
    assert edges == graph_edges(create_c2_graph(services, MemorySaver()))
    pairs = {(e["from"], e["to"]) for e in edges}
    assert ("repair", "validate_rules") in pairs
    assert ("extract", "end") in pairs
    assert ("start", "extract") in pairs
    assert {n for e in edges for n in (e["from"], e["to"])} - {"start", "end"} == set(NODE_ORDER)
    loop = next(e for e in edges if (e["from"], e["to"]) == ("validate_rules", "repair"))
    assert loop["conditional"] is True and loop["condition"] == "repair"


def test_tool_events_name_their_node_and_leak_no_identifiers(client):
    events = _run(client, _lines("price-of-development-followup"))
    tools = [e for e in events if e["type"] == "tool"]
    assert {(t["node"], t["tool"]) for t in tools} == {
        ("get_patient_history", "patient_records.get"),
        ("find_medications", "formulary.search"),
    }
    assert all(t["outcome"] == "allowed" for t in tools)
    assert "synthetic-demo-001" not in json.dumps(tools)
    stored = events[-1]["draft"]["data"]["tool_events"]
    assert [(t["node"], t["tool"]) for t in stored] == [(t["node"], t["tool"]) for t in tools]


def test_unknown_transcript_gets_the_fever_sample_and_says_so(client):
    events = _run(client, json.loads(FEVER.read_text()))
    scenario = events[0]["scenario"]
    assert (scenario["id"], scenario["matched"]) == (FALLBACK_ID, False)
    rx = events[-1]["draft"]["data"]["review_package"]["prescription"]
    assert rx["medications"][0]["medicine_name"]["value"] == "Paracetamol"


def test_fingerprint_lookup_picks_the_right_scenario():
    scenarios = load_scenarios()
    for name, scenario_id in [
        ("price-of-development", "price-of-development"),
        ("price-of-development-followup", "price-of-development-followup"),
    ]:
        found = match_scenario(Transcript.model_validate(_lines(name)), scenarios)
        assert found is not None and found.id == scenario_id
    fever = Transcript.model_validate(json.loads(FEVER.read_text()))
    assert match_scenario(fever, scenarios) is None
    # Speaker labels and IDs do not change the fingerprint; the words do.
    assert fingerprint(["a  b"]) == fingerprint(["a b"]) != fingerprint(["a c"])


def test_scenario_files_match_the_sample_files():
    for path in SCENARIO_DIR.glob("price_of_development*.json"):
        data = json.loads(path.read_text())
        sample = SAMPLES / f"{data['id']}.json"
        assert (
            fingerprint(line["text"] for line in json.loads(sample.read_text()))
            == data["fingerprint"]
        )


def _followup_draft() -> tuple[Prescription, Transcript]:
    transcript = Transcript.model_validate(_lines("price-of-development-followup"))
    raw = Prescription.model_validate(
        json.loads((SCENARIO_DIR / "price_of_development_followup.json").read_text())["extraction"]
    )
    rx, drops = post_check(raw, transcript)
    assert drops == []
    return rx, transcript


def _repair_template() -> str:
    return (REPO_ROOT / "prompts" / "c3_repair.v1.md").read_text()


def _answer(quote: str, evidence: list[str]) -> str:
    return json.dumps(
        {
            "proposals": [
                {"attribute": a, "value": "once at night", "evidence": evidence, "quote": quote}
                for a in ("dose", "frequency", "duration")
            ]
        }
    )


def test_a_scripted_repair_with_a_made_up_quote_is_rejected():
    rx, transcript = _followup_draft()
    bad = _answer("every night before sleep", ["u08"])
    outcome = RepairAgent(FakeLLM([bad, bad]), _repair_template()).run(rx, transcript)
    assert outcome.applied == []
    med = outcome.prescription.medications[0]  # type: ignore[union-attr]
    assert med.frequency.value is None and med.duration.value is None
    assert any("not word for word" in r.reason for r in outcome.records)


def test_a_scripted_repair_citing_a_patient_line_is_rejected():
    rx, transcript = _followup_draft()
    bad = _answer("How should I take them", ["u07"])
    outcome = RepairAgent(FakeLLM([bad, bad]), _repair_template()).run(rx, transcript)
    assert outcome.applied == []
    assert any("not a doctor line" in r.reason for r in outcome.records)


def test_approval_is_bound_to_the_exact_content(client):
    draft = _run(client, _lines("price-of-development-followup"))[-1]["draft"]
    old_hash = draft["content_hash"]
    returned = client.post(
        f"/c2/drafts/{draft['id']}/return",
        json={"expected_version": draft["version"]},
        headers=HEADERS,
    ).json()
    rx = returned["data"]["review_package"]["prescription"]
    rx["advice"][0]["value"] = "Wear a mask outdoors always"
    edited = client.post(
        f"/c2/drafts/{draft['id']}/edit",
        json={"expected_version": returned["version"], "prescription": rx},
        headers=HEADERS,
    ).json()
    assert edited["status"] == "pending_review" and edited["content_hash"] != old_hash
    stale = client.post(
        f"/c2/drafts/{draft['id']}/approve",
        json={"expected_version": edited["version"], "expected_hash": old_hash},
        headers=HEADERS,
    )
    assert stale.status_code == 409


def test_demo_switch_turns_the_agentic_parts_off(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("MEDSCRIBE_DEMO_AGENTIC", "0")
    client = TestClient(create_demo_app(static_dir=None))
    events = _run(client, _lines("price-of-development-followup"))
    assert events[0]["agentic"] == {"repair_loop": False, "guardrails": False}
    assert [e["status"] for e in _nodes(events, "repair")] == ["skipped"]
    assert "repair_report" not in events[-1]["draft"]["data"]["review_package"]


def test_config_lists_the_scripted_scenarios_in_demo_mode(client):
    config = client.get("/demo/config").json()
    assert config["mode"] == "offline" and config["model"] == "scripted sample"
    assert {sc["id"] for sc in config["scenarios"]} == {
        "price-of-development",
        "price-of-development-followup",
    }
    assert config["agentic"] == {"repair_loop": True, "guardrails": True}
