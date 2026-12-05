from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mcp import Client

from medscribe.mcp_clients import (
    MCPFormularyClient,
    MCPPatientRecordClient,
    MCPPrescriptionClient,
    MCPRulesClient,
)
from medscribe.mcp_servers.formulary import (
    HybridFormularySearch,
    create_formulary_server,
)
from medscribe.mcp_servers.formulary import (
    app as formulary_app,
)
from medscribe.mcp_servers.patient_records import (
    JsonPatientRecordStore,
    create_patient_records_server,
)
from medscribe.mcp_servers.patient_records import (
    app as patient_records_app,
)
from medscribe.mcp_servers.prescription import app as prescription_app
from medscribe.mcp_servers.prescription import create_prescription_server
from medscribe.mcp_servers.rules import app as rules_app
from medscribe.mcp_servers.rules import create_rules_server
from medscribe.retrieval.hybrid import HybridRetriever, load_formulary
from medscribe.storage import DraftRepository

FIXTURES = Path(__file__).parents[1] / "fixtures"


@pytest.mark.parametrize(
    ("app", "service"),
    [
        (formulary_app, "formulary"),
        (patient_records_app, "patient-records"),
        (rules_app, "rules"),
        (prescription_app, "prescription"),
    ],
)
def test_mcp_services_expose_health_route(app, service):
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": service}


def test_sync_graph_clients_call_in_process_mcp_servers():
    formulary_server = create_formulary_server(
        HybridFormularySearch(HybridRetriever(load_formulary(), top_k=5))
    )
    patient_server = create_patient_records_server(JsonPatientRecordStore())
    rules_server = create_rules_server()
    repository = DraftRepository("sqlite:///:memory:")
    repository.create_schema()
    repository.create_draft("client-draft", {"prescription": {"medications": []}})
    prescription_server = create_prescription_server(repository)

    candidates = MCPFormularyClient(formulary_server).search("Paracetamol")
    patient = MCPPatientRecordClient(patient_server).get_patient_record("synthetic-demo-001")
    transcript = json.loads((FIXTURES / "transcript_fever.json").read_text())
    findings = MCPRulesClient(rules_server).validate(
        {"lines": transcript},
        json.loads((FIXTURES / "rx_fever.json").read_text()),
    )
    prescription_client = MCPPrescriptionClient(prescription_server)
    draft = prescription_client.get_draft("client-draft")
    audit = prescription_client.get_audit_history("client-draft")

    assert candidates and candidates[0]["candidate_only"] is True
    assert patient is not None and patient["synthetic"] is True
    assert findings["prescription_changed"] is False
    assert draft["status"] == "pending_review"
    assert len(audit) == 1


@pytest.mark.anyio
async def test_formulary_mcp_returns_candidate_with_source_without_substitution():
    searcher = HybridFormularySearch(HybridRetriever(load_formulary(), top_k=5))
    server = create_formulary_server(searcher)
    async with Client(server) as client:
        result = await client.call_tool(
            "search_formulary",
            {"query": "Paracetamol", "top_k": 5},
        )

    assert not result.is_error, result.content
    candidates = result.structured_content["result"]
    assert candidates
    assert candidates[0].get("source_id"), sorted(candidates[0])
    assert candidates[0]["candidate_only"] is True
    assert candidates[0]["prescription_action"] is None


@pytest.mark.anyio
async def test_patient_record_mcp_returns_only_synthetic_records():
    server = create_patient_records_server(JsonPatientRecordStore())
    async with Client(server) as client:
        found = await client.call_tool(
            "get_patient_record",
            {"patient_id": "synthetic-demo-001"},
        )
        missing = await client.call_tool(
            "get_patient_record",
            {"patient_id": "not-in-dataset"},
        )

    assert not found.is_error, found.content
    assert found.structured_content is not None, found.content
    assert found.structured_content["found"] is True
    assert found.structured_content["record"]["synthetic"] is True
    assert missing.structured_content == {
        "found": False,
        "record": None,
        "source": "synthetic_local",
    }


@pytest.mark.anyio
async def test_rules_mcp_reports_findings_without_mutating_input():
    transcript = json.loads((FIXTURES / "transcript_fever.json").read_text())
    transcript = {"lines": transcript}
    prescription = json.loads((FIXTURES / "rx_fever.json").read_text())
    server = create_rules_server()
    async with Client(server) as client:
        result = await client.call_tool(
            "validate_prescription",
            {"transcript": transcript, "prescription": prescription},
        )

    assert not result.is_error, result.content
    assert result.structured_content is not None, result.content
    assert result.structured_content["prescription_changed"] is False
    assert isinstance(result.structured_content["findings"], list)


@pytest.mark.anyio
async def test_prescription_mcp_is_read_only():
    repository = DraftRepository("sqlite:///:memory:")
    repository.create_schema()
    repository.create_draft("mcp-draft", {"prescription": {"medications": []}})
    server = create_prescription_server(repository)
    async with Client(server) as client:
        tools = await client.list_tools()
        draft = await client.call_tool("get_draft", {"draft_id": "mcp-draft"})
        audit = await client.call_tool("get_audit_history", {"draft_id": "mcp-draft"})

    tool_names = {tool.name for tool in tools.tools}
    assert {"get_draft", "get_audit_history"} <= tool_names
    assert "approve_draft" not in tool_names
    assert not draft.is_error, draft.content
    assert draft.structured_content is not None, draft.content
    assert draft.structured_content["status"] == "pending_review"
    assert len(audit.structured_content["events"]) == 1
