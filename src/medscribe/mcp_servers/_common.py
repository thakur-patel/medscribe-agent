from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any

from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route


def run_http(server: Any, default_port: int) -> None:
    server.run(
        transport="streamable-http",
        host=os.environ.get("MCP_HOST", "0.0.0.0"),
        port=int(os.environ.get("MCP_PORT", default_port)),
        stateless_http=True,
    )


def create_asgi_app(server: Any, service_name: str, port: int) -> Starlette:
    allowed_hosts = [
        item.strip()
        for item in os.environ.get(
            "MCP_ALLOWED_HOSTS",
            f"localhost:{port},127.0.0.1:{port},{service_name}:{port}",
        ).split(",")
        if item.strip()
    ]
    mcp_app = server.streamable_http_app(
        stateless_http=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=allowed_hosts,
            allowed_origins=[],
        ),
    )

    async def health(_: Request) -> JSONResponse:
        return JSONResponse({"status": "ok", "service": service_name})

    @asynccontextmanager
    async def lifespan(_: Starlette):
        async with server.session_manager.run():
            yield

    return Starlette(
        routes=[Route("/health", health), Mount("/", app=mcp_app)],
        lifespan=lifespan,
    )
