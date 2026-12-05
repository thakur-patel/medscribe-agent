"""Provider-neutral vector embedding and cosine search protocols."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import sqrt
from typing import Protocol


class EmbeddingProvider(Protocol):
    """Implementations may wrap any provider, local model, or deterministic test fake."""

    def embed_texts(self, texts: list[str]) -> Sequence[Sequence[float]]:
        """Return one vector for each input text, preserving input order."""


EmbeddingCallable = object


@dataclass(frozen=True)
class VectorCandidate:
    entry: object
    score: float


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = sqrt(sum(a * a for a in left))
    right_norm = sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return max(-1.0, min(1.0, dot / (left_norm * right_norm)))


class VectorIndex:
    """In-memory vector search with an injected embedding provider."""

    def __init__(
        self,
        entries: list[object],
        provider: EmbeddingProvider | object | None,
    ) -> None:
        self.entries = list(entries)
        self.provider = provider
        self.vectors = self._embed_entries()

    def _embed_many(self, texts: list[str]) -> list[list[float]]:
        if self.provider is None:
            return []

        if hasattr(self.provider, "embed_texts"):
            raw = self.provider.embed_texts(texts)
        elif hasattr(self.provider, "embed"):
            raw = [self.provider.embed(text) for text in texts]
        elif callable(self.provider):
            raw = [self.provider(text) for text in texts]
        else:
            return []

        vectors: list[list[float]] = []
        for value in raw:
            vectors.append([float(number) for number in value])
        return vectors

    def _embed_entries(self) -> list[list[float]]:
        texts = [
            " ".join([str(getattr(entry, "name", "")), *getattr(entry, "aliases", ())])
            for entry in self.entries
        ]
        return self._embed_many(texts)

    def search(self, query: str, *, top_k: int = 10) -> list[VectorCandidate]:
        if not self.entries or not self.vectors:
            return []
        query_vectors = self._embed_many([query])
        if not query_vectors:
            return []

        candidates = [
            VectorCandidate(
                entry=entry,
                score=cosine_similarity(query_vectors[0], vector),
            )
            for entry, vector in zip(self.entries, self.vectors, strict=False)
        ]
        candidates.sort(key=lambda candidate: candidate.score, reverse=True)
        return candidates[: max(top_k, 0)]
