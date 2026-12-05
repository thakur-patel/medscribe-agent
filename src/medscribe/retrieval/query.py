"""Query normalisation for spoken or misspelled drug names (code only, no model)."""

from __future__ import annotations

import re

_STRENGTH = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|%)\b", re.I)
_NUMBER = re.compile(r"\b\d+(?:\.\d+)?\b")
_FILLER = {
    "tablet", "tablets", "tab", "tabs", "capsule", "capsules", "cap", "caps", "syrup",
    "injection", "drops", "cream", "ointment", "medicine", "drug", "the", "a", "an", "of",
    "please", "give", "take", "some",
}  # fmt: skip
_PHONETIC = (("ph", "f"), ("y", "i"), ("ck", "k"), ("ee", "i"), ("ou", "u"))


def _clean(query: str) -> str:
    text = _STRENGTH.sub(" ", query.casefold())
    text = _NUMBER.sub(" ", text)
    words = [w for w in re.findall(r"[^\W_]+", text, re.UNICODE) if w not in _FILLER]
    return " ".join(words)


def _phonetic(text: str) -> str:
    for old, new in _PHONETIC:
        text = text.replace(old, new)
    return re.sub(r"(.)\1+", r"\1", text)


def query_variants(query: str) -> list[str]:
    """The original query first, then cleaned, joined and sound-simplified forms."""
    cleaned = _clean(query)
    joined = cleaned.replace(" ", "")
    variants = [query, cleaned, joined, _phonetic(joined)]
    seen: list[str] = []
    for variant in variants:
        if variant and variant not in seen:
            seen.append(variant)
    return seen
