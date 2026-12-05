"""Find transcript mentions for extracted medication names without correcting them."""

from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz, process

from medscribe.grounding.normalizers import ValidationStatus
from medscribe.schemas import Transcript

_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "take",
    "the",
    "to",
    "use",
    "with",
}


@dataclass(frozen=True)
class MedicationMention:
    name: str
    normalized_name: str
    evidence: list[str]
    quote: str
    speakers: list[str]


@dataclass(frozen=True)
class MedicationCandidate:
    mention: MedicationMention
    score: float

    def to_dict(self) -> dict:
        return {
            "name": self.mention.name,
            "score": self.score,
            "evidence": self.mention.evidence,
            "quote": self.mention.quote,
            "speakers": self.mention.speakers,
        }


@dataclass(frozen=True)
class MedicationEntityFinding:
    stage: str
    field: str
    value: str
    evidence: list[str]
    quote: str | None
    status: ValidationStatus
    reason: str
    matching_mention: MedicationMention | None = None
    candidates: list[MedicationCandidate] | None = None

    def to_dict(self) -> dict:
        return {
            "stage": self.stage,
            "field": self.field,
            "value": self.value,
            "extracted_name": self.value,
            "evidence": self.evidence,
            "quote": self.quote,
            "matching_mention": (
                self.matching_mention.name if self.matching_mention is not None else None
            ),
            "candidates": [candidate.to_dict() for candidate in self.candidates or []],
            "status": self.status,
            "reason": self.reason,
        }


def normalize_medication_name(name: str) -> str:
    """Case-fold and collapse punctuation/whitespace without applying synonyms."""
    return " ".join(_WORD.findall(name.casefold()))


def extract_medication_mentions(transcript: Transcript) -> list[MedicationMention]:
    """Generate short phrase candidates, preserving exact source lines and speakers."""
    grouped: dict[str, MedicationMention] = {}
    for line in transcript.lines:
        words = list(_WORD.finditer(line.text))
        for start in range(len(words)):
            for end in range(start + 1, min(start + 5, len(words)) + 1):
                surface = line.text[words[start].start() : words[end - 1].end()]
                normalized = normalize_medication_name(surface)
                if not normalized or normalized in _STOPWORDS:
                    continue
                current = grouped.get(normalized)
                if current is None:
                    grouped[normalized] = MedicationMention(
                        name=surface,
                        normalized_name=normalized,
                        evidence=[line.id],
                        quote=line.text,
                        speakers=[line.speaker],
                    )
                else:
                    evidence = list(current.evidence)
                    quote = current.quote
                    speakers = list(current.speakers)
                    if line.id not in evidence:
                        evidence.append(line.id)
                        quote = f"{quote} | {line.text}"
                    if line.speaker not in speakers:
                        speakers.append(line.speaker)
                    grouped[normalized] = MedicationMention(
                        name=current.name,
                        normalized_name=normalized,
                        evidence=evidence,
                        quote=quote,
                        speakers=speakers,
                    )
    return list(grouped.values())


def match_exact(name: str, mentions: list[MedicationMention]) -> list[MedicationMention]:
    normalized = normalize_medication_name(name)
    if not normalized:
        return []
    return [mention for mention in mentions if mention.normalized_name == normalized]


def match_fuzzy_candidates(
    name: str,
    mentions: list[MedicationMention],
    *,
    score_cutoff: float = 75.0,
    limit: int = 5,
) -> list[MedicationCandidate]:
    """Discover similar transcript phrases; similarity never establishes identity."""
    normalized = normalize_medication_name(name)
    if len(normalized.replace(" ", "")) < 5 or limit < 1:
        return []

    word_count = len(normalized.split())
    choices = {
        mention.normalized_name: mention
        for mention in mentions
        if mention.normalized_name != normalized
        and len(mention.normalized_name.split()) == word_count
        and mention.normalized_name.split()[0] not in _STOPWORDS
        and mention.normalized_name.split()[-1] not in _STOPWORDS
    }
    matches = process.extract(
        normalized,
        list(choices),
        scorer=fuzz.ratio,
        score_cutoff=score_cutoff,
        limit=limit,
    )
    return [
        MedicationCandidate(mention=choices[candidate], score=float(score))
        for candidate, score, _ in matches
    ]


def validate_medication_entity(
    name: str,
    transcript: Transcript,
    *,
    field: str = "medicine_name",
) -> MedicationEntityFinding:
    mentions = extract_medication_mentions(transcript)
    exact = match_exact(name, mentions)
    if exact:
        mention = exact[0]
        return MedicationEntityFinding(
            stage="medication_entity",
            field=field,
            value=name,
            evidence=list(mention.evidence),
            quote=mention.quote,
            status="supported",
            reason="normalized medication name is explicitly mentioned in the transcript",
            matching_mention=mention,
        )

    candidates = match_fuzzy_candidates(name, mentions)
    if candidates:
        ambiguous = len(candidates) > 1 and candidates[0].score - candidates[1].score < 5
        reason = (
            "multiple similar transcript phrases; medication identity is ambiguous"
            if ambiguous
            else "similar transcript phrase found; spelling similarity does not establish identity"
        )
        evidence = list(
            dict.fromkeys(
                line_id for candidate in candidates for line_id in candidate.mention.evidence
            )
        )
        quotes = list(dict.fromkeys(candidate.mention.quote for candidate in candidates))
        return MedicationEntityFinding(
            stage="medication_entity",
            field=field,
            value=name,
            evidence=evidence,
            quote=" | ".join(quotes),
            status="ambiguous",
            reason=reason,
            candidates=candidates,
        )

    return MedicationEntityFinding(
        stage="medication_entity",
        field=field,
        value=name,
        evidence=[],
        quote=None,
        status="unsupported",
        reason="no exact or sufficiently similar medication mention found in transcript",
        candidates=[],
    )
