"""Read-only draft and audit MCP service; doctor decisions remain in the API."""

from __future__ import annotations

import os
from typing import Any

import uvicorn
from mcp.server import MCPServer
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from medscribe.mcp_servers._common import create_asgi_app
from medscribe.storage import DraftRepository


class DraftResult(BaseModel):
    id: str
    version: int
    status: str
    data: dict[str, Any]
    validated_version: int
    approved_by: str | None
    approval_comments: str | None
    created_at: str
    updated_at: str


class AuditResult(BaseModel):
    events: list[dict[str, Any]]


def create_prescription_server(repository: DraftRepository | None) -> MCPServer:
    server = MCPServer(
        "medscribe-prescription",
        instructions="Read draft and audit records. This service cannot approve or reject drafts.",
    )

    @server.tool()
    def get_draft(draft_id: str) -> DraftResult:
        """Read a draft by ID; never modify its status."""
        if repository is None:
            raise RuntimeError("prescription repository is not configured")
        try:
            return DraftResult.model_validate(repository.get_draft(draft_id))
        except KeyError as exc:
            raise ValueError("draft not found") from exc

    @server.tool()
    def get_audit_history(draft_id: str) -> AuditResult:
        """Read immutable audit events for a draft."""
        if repository is None:
            raise RuntimeError("prescription repository is not configured")
        try:
            return AuditResult(events=repository.list_audit(draft_id))
        except KeyError as exc:
            raise ValueError("draft not found") from exc
        except SQLAlchemyError as exc:
            raise RuntimeError("audit storage is unavailable") from exc

    return server


database_url = os.environ.get("DATABASE_URL")
default_repository = DraftRepository(database_url) if database_url else None
server = create_prescription_server(default_repository)
app = create_asgi_app(server, "prescription", 8004)


def app_factory():
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is required for the prescription MCP service")
    repository = DraftRepository(database_url)
    return create_asgi_app(create_prescription_server(repository), "prescription", 8004)


def main() -> None:
    uvicorn.run(
        app_factory(),
        host=os.environ.get("MCP_HOST", "0.0.0.0"),
        port=int(os.environ.get("MCP_PORT", 8004)),
    )


if __name__ == "__main__":
    main()
