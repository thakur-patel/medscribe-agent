"""Lexical retrieval for the synthetic C2 formulary."""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

_WORDS = re.compile(r"[^\W_]+", re.UNICODE)


def normalize_name(name: str) -> str:
    """Normalize names for exact matching only; do not apply clinical aliases."""
    return " ".join(_WORDS.findall(name.casefold()))


@dataclass(frozen=True)
class FormularyEntry:
    name: str
    aliases: tuple[str, ...] = ()
    synthetic: bool = True
    source_id: str = ""

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> FormularyEntry:
        raw_aliases = value.get("aliases", [])
        aliases = tuple(str(alias) for alias in raw_aliases if isinstance(alias, str))
        name = str(value["name"])
        source_id = str(value.get("source_id", ""))
        if not source_id:
            normalized = normalize_name(name)
            source_id = f"synthetic-formulary:{normalized.replace(chr(32), chr(45))}"
        return cls(
            name=name,
            source_id=source_id,
            aliases=aliases,
            synthetic=bool(value.get("synthetic", True)),
        )

    @property
    def normalized_name(self) -> str:
        return normalize_name(self.name)


@dataclass(frozen=True)
class LexicalCandidate:
    entry: FormularyEntry
    score: float
    matched_name: str
    match_kind: str


class LexicalIndex:
    """Small network-free lexical index for candidate discovery, not substitution."""

    def __init__(self, entries: list[FormularyEntry] | tuple[FormularyEntry, ...]) -> None:
        self.entries = list(entries)

    def search(self, query: str, *, top_k: int = 10) -> list[LexicalCandidate]:
        normalized_query = normalize_name(query)
        if not normalized_query:
            return []

        candidates: list[LexicalCandidate] = []
        for entry in self.entries:
            names = [(entry.name, entry.normalized_name, "name")]
            names.extend((alias, normalize_name(alias), "alias") for alias in entry.aliases)

            best: LexicalCandidate | None = None
            for surface, normalized, source_kind in names:
                if normalized_query == normalized:
                    candidate = LexicalCandidate(
                        entry=entry,
                        score=1.0,
                        matched_name=surface,
                        match_kind="exact" if source_kind == "name" else "alias_exact",
                    )
                else:
                    similarity = SequenceMatcher(
                        None,
                        normalized_query,
                        normalized,
                    ).ratio()
                    if normalized_query in normalized or normalized in normalized_query:
                        similarity = max(similarity, 0.82)
                    if similarity < 0.60:
                        continue
                    candidate = LexicalCandidate(
                        entry=entry,
                        score=round(similarity, 6),
                        matched_name=surface,
                        match_kind="fuzzy",
                    )

                if best is None or candidate.score > best.score:
                    best = candidate

            if best is not None:
                candidates.append(best)

        candidates.sort(
            key=lambda candidate: (
                candidate.score,
                candidate.entry.normalized_name,
            ),
            reverse=True,
        )
        return candidates[: max(top_k, 0)]


normalize_medication_name = normalize_name
match_normalized_exact = normalize_name
