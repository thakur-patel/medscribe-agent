"""Synthetic/local patient-record lookup MCP service; no external data is bundled."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol

from mcp.server import MCPServer
from pydantic import BaseModel

from medscribe.mcp_servers._common import create_asgi_app, run_http

_DATA = Path(__file__).resolve().parents[3] / "mcp_data" / "synthetic_patient_records.json"


class PatientRecordResult(BaseModel):
    found: bool
    record: dict[str, Any] | None
    source: str


class PatientRecordStore(Protocol):
    def get_patient_record(self, patient_id: str) -> dict | None: ...


class JsonPatientRecordStore:
    def __init__(self, path: Path = _DATA):
        self._records = {
            record["patient_id"]: record for record in json.loads(path.read_text(encoding="utf-8"))
        }

    def get_patient_record(self, patient_id: str) -> dict | None:
        record = self._records.get(patient_id)
        return dict(record) if record is not None else None


def create_patient_records_server(store: PatientRecordStore) -> MCPServer:
    server = MCPServer(
        "medscribe-patient-records",
        instructions="Returns only explicitly requested patient history records.",
    )

    @server.tool()
    def get_patient_record(patient_id: str) -> PatientRecordResult:
        """Fetch a patient record by its internal ID; return no data when absent."""
        record = store.get_patient_record(patient_id)
        return PatientRecordResult(
            found=record is not None,
            record=record,
            source=(
                "synthetic_local"
                if isinstance(store, JsonPatientRecordStore)
                else "configured_store"
            ),
        )

    return server


server = create_patient_records_server(JsonPatientRecordStore())
app = create_asgi_app(server, "patient-records", 8002)


if __name__ == "__main__":
    run_http(server, 8002)
