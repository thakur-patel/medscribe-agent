"""C2 synthetic formulary retrieval package."""

from medscribe.retrieval.embeddings import EmbeddingProvider, VectorIndex, cosine_similarity
from medscribe.retrieval.hybrid import (
    HybridFormularyRetriever,
    HybridRetriever,
    RetrievalCandidate,
    load_formulary,
)
from medscribe.retrieval.lexical import (
    FormularyEntry,
    LexicalCandidate,
    LexicalIndex,
    normalize_medication_name,
    normalize_name,
)

__all__ = [
    "EmbeddingProvider",
    "FormularyEntry",
    "HybridFormularyRetriever",
    "HybridRetriever",
    "LexicalCandidate",
    "LexicalIndex",
    "RetrievalCandidate",
    "VectorIndex",
    "cosine_similarity",
    "load_formulary",
    "normalize_medication_name",
    "normalize_name",
]
