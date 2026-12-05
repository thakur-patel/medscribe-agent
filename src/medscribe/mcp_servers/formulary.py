"""MCP formulary search service; results are candidates for clinician review only."""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from typing import Protocol

from mcp.server import MCPServer
from openai import OpenAI

from medscribe.c2_config import load_c2_config
from medscribe.config import load_config
from medscribe.mcp_servers._common import create_asgi_app, run_http
from medscribe.retrieval.hybrid import HybridRetriever, load_formulary


@dataclass(frozen=True)
class EmbeddingTelemetry:
    call_count: int
    total_latency_s: float
    provider_cost_usd: float | None


class FormularySearch(Protocol):
    def search(self, query: str, *, top_k: int = 5) -> list[dict[str, object]]: ...


class HybridFormularySearch:
    def __init__(self, retriever: HybridRetriever | None = None):
        self._retriever = retriever or HybridRetriever(load_formulary(), top_k=5)

    def search(self, query: str, *, top_k: int = 5) -> list[dict[str, object]]:
        if not query.strip():
            raise ValueError("formulary query cannot be empty")
        if not 1 <= top_k <= 50:
            raise ValueError("top_k must be between 1 and 50")
        return [candidate.to_dict() for candidate in self._retriever.retrieve(query)[:top_k]]


class OpenRouterEmbeddingProvider:
    def __init__(self, *, model: str, base_url: str, api_key: str):
        self.model = model
        self.client = OpenAI(base_url=base_url, api_key=api_key)
        self._lock = threading.Lock()
        self._costs: list[float | None] = []
        self._latencies: list[float] = []

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        start = time.perf_counter()
        response = self.client.embeddings.create(
            model=self.model,
            input=texts,
            extra_body={"usage": {"include": True}},
        )
        latency = time.perf_counter() - start
        usage = getattr(response, "usage", None)
        reported_cost = getattr(usage, "cost", None)
        with self._lock:
            self._costs.append(float(reported_cost) if reported_cost is not None else None)
            self._latencies.append(latency)
        return [item.embedding for item in response.data]

    def embed(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]

    def embed_query(self, text: str) -> list[float]:
        return self.embed(text)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.embed_texts(texts)

    def telemetry(self) -> EmbeddingTelemetry:
        with self._lock:
            costs = list(self._costs)
            latencies = list(self._latencies)
        provider_cost = (
            None
            if any(cost is None for cost in costs)
            else sum(cost for cost in costs if cost is not None)
        )
        return EmbeddingTelemetry(
            call_count=len(costs),
            total_latency_s=sum(latencies),
            provider_cost_usd=provider_cost,
        )


def create_formulary_server(searcher: FormularySearch | None = None) -> MCPServer:
    service = searcher or HybridFormularySearch()
    server = MCPServer(
        "medscribe-formulary",
        instructions=(
            "Search formulary entries for review. Results never authorize changing a "
            "doctor-prescribed medication."
        ),
    )

    @server.tool()
    def search_formulary(query: str, top_k: int = 5) -> list[dict[str, object]]:
        """Return ranked formulary candidates with source IDs; never substitute them."""
        return service.search(query, top_k=top_k)

    return server


server = create_formulary_server()
app = create_asgi_app(server, "formulary", 8001)


def app_factory():
    c2_config = load_c2_config()
    app_config = load_config()
    api_key = os.environ.get(app_config.api_key_env)
    if not api_key:
        raise RuntimeError(f"Set {app_config.api_key_env} before starting formulary search")
    embedder = OpenRouterEmbeddingProvider(
        model=c2_config.embeddings.model,
        base_url=app_config.base_url,
        api_key=api_key,
    )
    retriever = HybridRetriever(
        load_formulary(),
        embedding_provider=embedder,
        lexical_weight=c2_config.retrieval.lexical_weight,
        vector_weight=c2_config.retrieval.vector_weight,
        top_k=c2_config.retrieval.top_k,
    )
    searcher = HybridFormularySearch(retriever)
    return create_asgi_app(create_formulary_server(searcher), "formulary", 8001)


if __name__ == "__main__":
    run_http(server, 8001)
