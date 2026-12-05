"""Deterministic C1 validator MCP tools."""

from __future__ import annotations

from typing import Any

from mcp.server import MCPServer
from pydantic import BaseModel, ConfigDict, ValidationError

from medscribe.grounding.field_validator import validate_medication_fields
from medscribe.grounding.numeric_validator import validate_prescription_numerics
from medscribe.mcp_servers._common import create_asgi_app, run_http
from medscribe.pipeline.evidence_matcher import assess_prescription
from medscribe.pipeline.post_check import post_check
from medscribe.schemas import Prescription, Transcript


class RulesResult(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    prescription_changed: bool
    findings: list[dict[str, Any]]
    post_check_drops: list[dict[str, Any]]


def create_rules_server() -> MCPServer:
    server = MCPServer(
        "medscribe-rules",
        instructions="Runs deterministic evidence, numeric, and medication-field checks.",
    )

    @server.tool()
    def validate_prescription(
        transcript: dict[str, Any],
        prescription: dict[str, Any],
    ) -> RulesResult:
        """Validate a draft without editing or repairing any prescription values."""
        try:
            parsed_transcript = Transcript.model_validate(transcript)
            parsed_prescription = Prescription.model_validate(prescription)
        except ValidationError as exc:
            raise ValueError(f"invalid transcript or prescription: {exc}") from exc
        _, post_check_drops = post_check(parsed_prescription, parsed_transcript)
        findings = [
            *assess_prescription(parsed_prescription, parsed_transcript),
            *validate_prescription_numerics(parsed_prescription),
            *validate_medication_fields(parsed_prescription, parsed_transcript),
        ]
        return RulesResult(
            prescription_changed=False,
            findings=[finding.to_dict() for finding in findings],
            post_check_drops=[drop.to_dict() for drop in post_check_drops],
        )

    return server


server = create_rules_server()
app = create_asgi_app(server, "rules", 8003)


if __name__ == "__main__":
    run_http(server, 8003)
