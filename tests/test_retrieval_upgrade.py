"""RRF, query normalisation and rerank. Defaults must keep the old behaviour."""

from __future__ import annotations

import json
import math

from eval.retrieval.run import load_queries, score
from medscribe.llm import FakeLLM
from medscribe.retrieval.hybrid import HybridRetriever, load_formulary
from medscribe.retrieval.query import query_variants
from medscribe.retrieval.rerank import LLMReranker


class NgramEmbedder:
    """Deterministic character-trigram embedding, no network."""

    def embed_texts(self, texts):
        out = []
        for text in texts:
            vec = [0.0] * 64
            t = f"  {text.lower()} "
            for i in range(len(t) - 2):
                vec[hash(t[i : i + 3]) % 64] += 1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out


def _retriever(**kwargs):
    return HybridRetriever(load_formulary(), embedding_provider=NgramEmbedder(), top_k=5, **kwargs)


def test_defaults_keep_the_weighted_sum_behaviour():
    default = _retriever()
    explicit = _retriever(fusion="weighted", normalize_queries=False, reranker=None)
    for query in ["paracetamol", "ibu profen", "warfarin"]:
        assert [c.to_dict() for c in default.retrieve(query)] == [
            c.to_dict() for c in explicit.retrieve(query)
        ]


def test_rrf_returns_the_exact_match_first_and_scores_are_in_range():
    result = _retriever(fusion="rrf").retrieve("Losartan")
    assert result[0].name == "Losartan" and result[0].exact_match
    assert all(0.0 <= c.hybrid_score <= 1.0 for c in result)


def test_query_variants_strip_strength_and_form_and_join_spoken_syllables():
    assert "paracetamol" in query_variants("tab paracetamol 500 mg")
    assert "ibuprofen" in query_variants("ibu profen")
    assert "metformin" in query_variants("metphormin")
    assert query_variants("Losartan")[0] == "Losartan"


def test_normalised_matches_are_never_exact_and_always_need_review():
    result = _retriever(normalize_queries=True).retrieve("metphormin")
    hit = next(c for c in result if c.name == "Metformin")
    assert hit.exact_match is False and hit.clinician_review is True


def test_reranker_only_reorders_and_ignores_unknown_ids():
    base = _retriever().retrieve("Claritin")
    ids = [c.source_id for c in base]
    answer = json.dumps({"order": ["not-a-real-id", ids[-1], ids[-1]]})
    llm = FakeLLM(lambda messages: answer)
    reranker = LLMReranker(llm, "{{QUERY}}|{{CANDIDATES}}")
    out = reranker.rerank("Claritin", base)
    assert sorted(c.source_id for c in out) == sorted(ids)  # nothing added, nothing removed
    assert out[0].source_id == ids[-1]
    assert out[0].clinician_review is True
    assert all(c.prescription_action is None and c.candidate_only for c in out)


def test_reranker_failure_leaves_the_order_alone():
    base = _retriever().retrieve("Claritin")

    def boom(messages):
        raise RuntimeError("down")

    out = LLMReranker(FakeLLM(boom), "{{QUERY}}{{CANDIDATES}}").rerank("Claritin", base)
    assert [c.source_id for c in out] == [c.source_id for c in base]


def test_rerank_runs_inside_the_retriever_and_still_returns_candidates_only():
    llm = FakeLLM(lambda messages: json.dumps({"order": []}))
    retriever = _retriever(reranker=LLMReranker(llm, "{{QUERY}}{{CANDIDATES}}"))
    out = retriever.retrieve("paracetamol")
    assert out and all(c.prescription_action is None for c in out)


def test_query_set_has_at_least_thirty_labelled_queries():
    queries = load_queries()
    assert len(queries) >= 30
    assert any(q["gold"] is None for q in queries)
    assert all(q["provenance"].startswith("agent-drafted") for q in queries)


def test_scoring_function_counts_confident_wrong_matches():
    class Always:
        def retrieve(self, query):
            return _retriever().retrieve("paracetamol")

    result = score(
        [{"id": "x", "query": "warfarin", "gold": None, "tags": []}],
        Always(),
    )
    assert result["confident_wrong_count"] == 1
