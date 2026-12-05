"""C2 hybrid formulary candidate retrieval."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path

from medscribe.retrieval.embeddings import EmbeddingProvider, VectorIndex
from medscribe.retrieval.lexical import FormularyEntry, LexicalIndex, normalize_name
from medscribe.retrieval.query import query_variants

_DEFAULT_DATA = Path(__file__).resolve().parents[3] / "mcp_data" / "synthetic_formulary.json"


def load_formulary(path: str | Path | None = None) -> list[FormularyEntry]:
    """Load the synthetic formulary; this never performs a network or drug lookup."""
    source = Path(path) if path is not None else _DEFAULT_DATA
    with source.open("r", encoding="utf-8-sig") as handle:
        payload = json.load(handle)
    if not isinstance(payload, list):
        raise ValueError("Synthetic formulary JSON must contain a list")
    return [FormularyEntry.from_dict(item) for item in payload if isinstance(item, dict)]


def _levenshtein(left: str, right: str) -> int:
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for row, left_char in enumerate(left, start=1):
        current = [row]
        for column, right_char in enumerate(right, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (left_char != right_char),
                )
            )
        previous = current
    return previous[-1]


@dataclass(frozen=True)
class RetrievalCandidate:
    """A candidate only; this object can never carry a prescription action."""

    name: str
    source_id: str
    normalized_name: str
    matched_name: str
    match_kind: str
    exact_match: bool
    name_difference: bool
    fuzzy_match: bool
    sound_alike: bool
    clinician_review: bool
    lexical_score: float
    vector_score: float
    hybrid_score: float
    candidate_only: bool = True
    prescription_action: None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "source_id": self.source_id,
            "normalized_name": self.normalized_name,
            "matched_name": self.matched_name,
            "match_kind": self.match_kind,
            "exact_match": self.exact_match,
            "name_difference": self.name_difference,
            "fuzzy_match": self.fuzzy_match,
            "sound_alike": self.sound_alike,
            "clinician_review": self.clinician_review,
            "lexical_score": self.lexical_score,
            "vector_score": self.vector_score,
            "hybrid_score": self.hybrid_score,
            "candidate_only": self.candidate_only,
            "prescription_action": self.prescription_action,
        }


class HybridRetriever:
    """Combine exact lexical evidence and injected vector similarity without mutation."""

    def __init__(
        self,
        entries: Iterable[FormularyEntry] | None = None,
        *,
        formulary: Iterable[FormularyEntry] | None = None,
        embedding_provider: EmbeddingProvider | object | None = None,
        embedder: EmbeddingProvider | object | None = None,
        lexical_weight: float = 0.6,
        vector_weight: float = 0.4,
        top_k: int = 10,
        fusion: str = "weighted",
        rrf_k: int = 60,
        normalize_queries: bool = False,
        reranker: object | None = None,
    ) -> None:
        if fusion not in {"weighted", "rrf"}:
            raise ValueError("fusion must be 'weighted' or 'rrf'")
        self.fusion = fusion
        self.rrf_k = int(rrf_k)
        self.normalize_queries = bool(normalize_queries)
        self.reranker = reranker
        source_entries = entries if entries is not None else formulary
        if source_entries is None:
            source_entries = load_formulary()
        self.entries = list(source_entries)
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        if lexical_weight < 0 or vector_weight < 0:
            raise ValueError("weights must be non-negative")
        if lexical_weight == 0 and vector_weight == 0:
            raise ValueError("at least one retrieval weight must be positive")

        provider = embedding_provider if embedding_provider is not None else embedder
        self.lexical_weight = float(lexical_weight)
        self.vector_weight = float(vector_weight)
        self.top_k = int(top_k)
        self.lexical = LexicalIndex(self.entries)
        self.vectors = VectorIndex(self.entries, provider)

    @classmethod
    def from_json(
        cls,
        path: str | Path | None = None,
        **kwargs: object,
    ) -> HybridRetriever:
        return cls(load_formulary(path), **kwargs)

    def retrieve(self, query: str) -> list[RetrievalCandidate]:
        if not self.normalize_queries:
            result = self._retrieve_one(query)
        else:
            best: dict[str, RetrievalCandidate] = {}
            for index, variant in enumerate(query_variants(query)):
                for candidate in self._retrieve_one(variant):
                    if index > 0:
                        # Found through a rewritten query: never an exact match, always review.
                        candidate = replace(candidate, exact_match=False, clinician_review=True)
                    current = best.get(candidate.source_id)
                    if current is None or candidate.hybrid_score > current.hybrid_score:
                        best[candidate.source_id] = candidate
            result = sorted(best.values(), key=lambda c: c.hybrid_score, reverse=True)
            result = result[: self.top_k]
        if self.reranker is not None:
            result = self.reranker.rerank(query, result)  # type: ignore[attr-defined]
        return result

    def _retrieve_one(self, query: str) -> list[RetrievalCandidate]:
        lexical_hits = self.lexical.search(query, top_k=max(self.top_k * 3, 1))
        vector_hits = self.vectors.search(query, top_k=max(self.top_k * 3, 1))

        combined: dict[str, dict[str, object]] = {}
        for hit in lexical_hits:
            key = hit.entry.normalized_name
            combined.setdefault(key, {"entry": hit.entry, "lexical": 0.0, "vector": 0.0})
            combined[key]["lexical"] = max(float(combined[key]["lexical"]), hit.score)
            combined[key]["matched_name"] = hit.matched_name
            combined[key]["match_kind"] = hit.match_kind

        for hit in vector_hits:
            key = hit.entry.normalized_name
            combined.setdefault(key, {"entry": hit.entry, "lexical": 0.0, "vector": 0.0})
            combined[key]["vector"] = max(
                float(combined[key]["vector"]),
                (float(hit.score) + 1.0) / 2.0,
            )

        if self.fusion == "rrf":
            for rank, hit in enumerate(lexical_hits, start=1):
                combined[hit.entry.normalized_name]["rrf"] = float(
                    combined[hit.entry.normalized_name].get("rrf", 0.0)
                ) + 1.0 / (self.rrf_k + rank)
            for rank, hit in enumerate(vector_hits, start=1):
                combined[hit.entry.normalized_name]["rrf"] = float(
                    combined[hit.entry.normalized_name].get("rrf", 0.0)
                ) + 1.0 / (self.rrf_k + rank)
            n_lists = (1 if lexical_hits else 0) + (1 if vector_hits else 0)
            rrf_norm = max(n_lists, 1) / (self.rrf_k + 1)

        weight_total = self.lexical_weight + self.vector_weight
        candidates: list[RetrievalCandidate] = []
        normalized_query = normalize_name(query)
        for record in combined.values():
            entry: FormularyEntry = record["entry"]
            lexical_score = float(record["lexical"])
            vector_score = float(record["vector"])
            hybrid_score = (
                (lexical_score * self.lexical_weight) + (vector_score * self.vector_weight)
            ) / weight_total
            if self.fusion == "rrf":
                hybrid_score = float(record.get("rrf", 0.0)) / rrf_norm

            matched_name = str(record.get("matched_name", entry.name))
            match_kind = str(record.get("match_kind", "vector"))
            exact_match = match_kind == "exact" and normalize_name(matched_name) == normalized_query
            name_difference = entry.normalized_name != normalized_query

            fuzzy_match = not exact_match and lexical_score >= 0.60
            query_distance = _levenshtein(normalized_query, entry.normalized_name)
            sound_alike = (
                not exact_match
                and bool(normalized_query)
                and bool(entry.normalized_name)
                and normalized_query[0] == entry.normalized_name[0]
                and query_distance <= 2
            )
            clinician_review = not exact_match or name_difference

            candidates.append(
                RetrievalCandidate(
                    name=entry.name,
                    source_id=entry.source_id,
                    normalized_name=entry.normalized_name,
                    matched_name=matched_name,
                    match_kind=match_kind,
                    exact_match=exact_match,
                    name_difference=name_difference,
                    fuzzy_match=fuzzy_match,
                    sound_alike=sound_alike,
                    clinician_review=clinician_review,
                    lexical_score=round(lexical_score, 6),
                    vector_score=round(vector_score, 6),
                    hybrid_score=round(hybrid_score, 6),
                )
            )

        candidates.sort(key=lambda candidate: candidate.hybrid_score, reverse=True)
        return candidates[: self.top_k]

    search = retrieve


HybridFormularyRetriever = HybridRetriever
