"""Synchronous graph-facing adapters for asynchronous MCP v2 clients."""

from __future__ import annotations

import asyncio
from typing import Any

from mcp import Client


class MCPToolClient:
    def __init__(self, connection: str | Any):
        self._connection = connection.rstrip("/") if isinstance(connection, str) else connection

    def call(self, tool_name: str, arguments: dict[str, Any]) -> Any:
        return asyncio.run(self._call_async(tool_name, arguments))

    async def _call_async(self, tool_name: str, arguments: dict[str, Any]) -> Any:
        async with Client(self._connection) as client:
            result = await client.call_tool(tool_name, arguments)
        if result.is_error:
            errors = [getattr(content, "text", "") for content in result.content]
            raise RuntimeError(f"MCP tool {tool_name!r} failed: {'; '.join(errors)}")
        if result.structured_content is None:
            raise RuntimeError(f"MCP tool {tool_name!r} returned no structured result")
        return result.structured_content


class MCPFormularyClient:
    def __init__(self, connection: str | Any):
        self._client = MCPToolClient(connection)

    def search(self, query: str, *, top_k: int = 5) -> list[dict[str, object]]:
        result = self._client.call("search_formulary", {"query": query, "top_k": top_k})
        candidates = result.get("result") if isinstance(result, dict) else result
        if not isinstance(candidates, list):
            raise RuntimeError("formulary MCP response has an invalid candidate list")
        if not all(isinstance(candidate, dict) for candidate in candidates):
            raise RuntimeError("formulary MCP response contains an invalid candidate")
        return candidates


class MCPPatientRecordClient:
    def __init__(self, connection: str | Any):
        self._client = MCPToolClient(connection)

    def get_patient_record(self, patient_id: str) -> dict[str, Any] | None:
        result = self._client.call("get_patient_record", {"patient_id": patient_id})
        if not isinstance(result, dict) or not isinstance(result.get("found"), bool):
            raise RuntimeError("patient-record MCP response is invalid")
        record = result.get("record")
        if record is not None and not isinstance(record, dict):
            raise RuntimeError("patient-record MCP returned an invalid record shape")
        return record


class MCPRulesClient:
    def __init__(self, connection: str | Any):
        self._client = MCPToolClient(connection)

    def validate(self, transcript: dict, prescription: dict) -> dict[str, Any]:
        result = self._client.call(
            "validate_prescription",
            {"transcript": transcript, "prescription": prescription},
        )
        if not isinstance(result, dict) or not isinstance(result.get("findings"), list):
            raise RuntimeError("rules MCP response is invalid")
        return result


class MCPPrescriptionClient:
    def __init__(self, connection: str | Any):
        self._client = MCPToolClient(connection)

    def get_draft(self, draft_id: str) -> dict[str, Any]:
        result = self._client.call("get_draft", {"draft_id": draft_id})
        if not isinstance(result, dict):
            raise RuntimeError("prescription MCP returned an invalid draft")
        return result

    def get_audit_history(self, draft_id: str) -> list[dict[str, Any]]:
        result = self._client.call("get_audit_history", {"draft_id": draft_id})
        events = result.get("events") if isinstance(result, dict) else None
        if not isinstance(events, list) or not all(isinstance(event, dict) for event in events):
            raise RuntimeError("prescription MCP returned an invalid audit history")
        return events
