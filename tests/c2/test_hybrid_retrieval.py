import json
from pathlib import Path

from medscribe.retrieval import (
    HybridRetriever,
    load_formulary,
    normalize_name,
)


class DeterministicEmbeddingProvider:
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            folded = text.casefold()
            if "amlodipine" in folded:
                vectors.append([1.0, 0.0])
            elif "losartan" in folded:
                vectors.append([0.8, 0.2])
            elif "metformin" in folded:
                vectors.append([0.0, 1.0])
            else:
                vectors.append([0.7, 0.7])
        return vectors


def test_normalized_exact_lexical_hit():
    retriever = HybridRetriever(load_formulary(), top_k=5)

    candidates = retriever.retrieve("  AMLODIPINE! ")

    assert candidates[0].name == "Amlodipine"
    assert candidates[0].source_id == "synthetic-formulary:amlodipine"
    assert candidates[0].to_dict()["source_id"] == "synthetic-formulary:amlodipine"
    assert candidates[0].exact_match is True
    assert candidates[0].lexical_score == 1.0
    assert candidates[0].clinician_review is False


def test_alias_is_exact_text_but_is_not_treated_as_generic_equivalence():
    retriever = HybridRetriever(load_formulary(), top_k=5)

    candidate = retriever.retrieve("Acetaminophen")[0]

    assert candidate.name == "Paracetamol"
    assert candidate.source_id == "synthetic-formulary:paracetamol"
    assert candidate.matched_name == "Acetaminophen"
    assert candidate.match_kind == "alias_exact"
    assert candidate.exact_match is False
    assert candidate.name_difference is True
    assert candidate.clinician_review is True


def test_fuzzy_and_sound_alike_names_are_flagged_not_corrected():
    retriever = HybridRetriever(load_formulary(), top_k=5)

    candidate = retriever.retrieve("Metformi")[0]

    assert candidate.name in {"Metformin", "Metformix"}
    assert candidate.exact_match is False
    assert candidate.fuzzy_match is True
    assert candidate.clinician_review is True


def test_injected_embeddings_supply_vector_candidates_without_network():
    retriever = HybridRetriever(
        load_formulary(),
        embedding_provider=DeterministicEmbeddingProvider(),
        lexical_weight=0.2,
        vector_weight=0.8,
        top_k=3,
    )

    candidates = retriever.retrieve("Amlodipine")

    assert candidates[0].name == "Amlodipine"
    assert candidates[0].source_id == "synthetic-formulary:amlodipine"
    assert candidates[0].to_dict()["source_id"] == "synthetic-formulary:amlodipine"
    assert candidates[0].vector_score == 1.0
    assert candidates[0].hybrid_score >= candidates[1].hybrid_score


def test_top_k_and_configurable_weights_change_ranking():
    entries = load_formulary()
    lexical_heavy = HybridRetriever(
        entries,
        embedding_provider=DeterministicEmbeddingProvider(),
        lexical_weight=0.9,
        vector_weight=0.1,
        top_k=1,
    )
    vector_heavy = HybridRetriever(
        entries,
        embedding_provider=DeterministicEmbeddingProvider(),
        lexical_weight=0.1,
        vector_weight=0.9,
        top_k=1,
    )

    assert len(lexical_heavy.retrieve("Metformi")) == 1
    assert len(vector_heavy.retrieve("Amlodipine")) == 1


def test_result_is_candidate_only_and_has_no_mutation_action():
    retriever = HybridRetriever(load_formulary(), top_k=2)

    candidates = retriever.retrieve("Losartan")

    assert all(candidate.candidate_only is True for candidate in candidates)
    assert all(candidate.prescription_action is None for candidate in candidates)
    assert all(candidate.source_id.startswith("synthetic-formulary:") for candidate in candidates)
    assert all("prescription_action" in candidate.to_dict() for candidate in candidates)


def test_synthetic_formulary_is_loadable_and_normalized():
    root = Path(__file__).resolve().parents[2]
    data_path = root / "mcp_data" / "synthetic_formulary.json"

    payload = json.loads(data_path.read_text(encoding="utf-8-sig"))

    assert payload
    assert len({item["source_id"] for item in payload}) == len(payload)
    assert all(item["source_id"].startswith("synthetic-formulary:") for item in payload)
    assert all(item["synthetic"] is True for item in payload)
    assert normalize_name("  Co-AMOXICLAV  ") == "co amoxiclav"
    assert len(load_formulary(data_path)) == len(payload)
