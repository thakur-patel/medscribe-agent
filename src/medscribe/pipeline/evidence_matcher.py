"""Deterministically compare extracted fields with their cited transcript evidence."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from medscribe.grounding.normalizers import hindi_number_at
from medscribe.pipeline.post_check import Drop
from medscribe.schemas import Field, Prescription, Transcript

_TOKEN = re.compile(r"\d+(?:\.\d+)?|[a-z]+", re.IGNORECASE)
_NEGATIONS = {"denies", "denied", "never", "no", "not", "none", "without"}
_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "been",
    "by",
    "do",
    "does",
    "for",
    "from",
    "i",
    "in",
    "is",
    "it",
    "my",
    "of",
    "on",
    "the",
    "this",
    "to",
    "was",
    "were",
    "with",
    "you",
    "your",
}
_HINDI_UNIT_WORDS = {"din": "day", "baar": "time"}
_NUMBER_WORDS = {
    "zero": 0,
    "one": 1,
    "once": 1,
    "two": 2,
    "twice": 2,
    "three": 3,
    "thrice": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}


@dataclass(frozen=True)
class GroundingFinding:
    path: str
    value: object
    cited_evidence: list[str]
    quote: str | None
    matching_evidence: list[str]
    status: str
    reason: str

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "value": self.value,
            "cited_evidence": self.cited_evidence,
            "quote": self.quote,
            "matching_evidence": self.matching_evidence,
            "status": self.status,
            "reason": self.reason,
        }


def _surface_tokens(text: str) -> list[str]:
    return [token.casefold() for token in _TOKEN.findall(text)]


def _semantic_tokens(text: str) -> list[str]:
    raw = _surface_tokens(text)
    tokens: list[str] = []
    index = 0
    while index < len(raw):
        token = raw[index]
        number = _NUMBER_WORDS.get(token)
        if number is None:
            number = hindi_number_at(raw, index)
        if token in _HINDI_UNIT_WORDS:  # din = day, baar = time, so "teen baar" meets "3 times"
            token = _HINDI_UNIT_WORDS[token]
        if number in {20, 30, 40, 50, 60, 70, 80, 90} and index + 1 < len(raw):
            unit = _NUMBER_WORDS.get(raw[index + 1])
            if unit is not None and 1 <= unit <= 9:
                tokens.append(str(number + unit))
                index += 2
                continue
        if number is not None:
            token = str(number)
        elif token == "daily":
            token = "day"
        elif token.endswith("ies") and len(token) > 4:
            token = token[:-3] + "y"
        elif token.endswith("es") and len(token) > 5:
            token = token[:-2]
        elif token.endswith("s") and len(token) > 4 and not token.endswith("ss"):
            token = token[:-1]
        if token not in _STOPWORDS:
            tokens.append(token)
        index += 1
    return tokens


def _contains_sequence(tokens: list[str], sequence: list[str]) -> bool:
    return any(tokens[index : index + len(sequence)] == sequence for index in range(len(tokens)))


def _negation_conflict(value_tokens: list[str], quote_tokens: list[str]) -> bool:
    value_negative = _NEGATIONS.intersection(value_tokens)
    quote_negative_targets: set[str] = set()
    for index, token in enumerate(quote_tokens):
        if token in _NEGATIONS:
            for target in quote_tokens[index + 1 : index + 4]:
                if target not in {"but", "however"}:
                    quote_negative_targets.add(target)

    if value_negative and not _NEGATIONS.intersection(quote_tokens):
        return True
    if not value_negative:
        for index in range(len(quote_tokens)):
            if quote_tokens[index : index + len(value_tokens)] != value_tokens:
                continue
            if index and quote_tokens[index - 1] in _NEGATIONS:
                return True

    value_targets = {
        token
        for index, token in enumerate(value_tokens)
        if any(previous in _NEGATIONS for previous in value_tokens[max(0, index - 3) : index])
    }
    shared = set(value_tokens) & set(quote_tokens)
    return any((token in value_targets) != (token in quote_negative_targets) for token in shared)


def _quoted_line_ids(quote: str, transcript: Transcript) -> list[str]:
    quote_tokens = _surface_tokens(quote)
    if not quote_tokens:
        return []
    return [
        line.id
        for line in transcript.lines
        if _contains_sequence(_surface_tokens(line.text), quote_tokens)
    ]


def find_evidence(path: str, field: Field, transcript: Transcript) -> GroundingFinding:
    """Assess a non-null field against its exact quote and cited transcript lines."""
    value = field.value
    quote = field.quote
    cited = list(field.evidence)
    matching = _quoted_line_ids(quote, transcript) if quote else []
    lines = transcript.by_id()
    unknown = [line_id for line_id in cited if line_id not in lines]

    def finding(status: str, reason: str) -> GroundingFinding:
        return GroundingFinding(path, value, cited, quote, matching, status, reason)

    if value is None:
        return finding("supported", "null values require no grounding")
    if not cited:
        return finding("unsupported", "no evidence cited")
    if unknown:
        return finding("unsupported", f"unknown evidence IDs: {unknown}")
    if not quote:
        return finding("unsupported", "non-null value has no supporting quote")
    if not matching:
        return finding("unsupported", "quote is not an exact excerpt from the transcript")
    if not set(cited).intersection(matching):
        return finding("unsupported", "quote is not present in the cited evidence lines")

    value_tokens = _semantic_tokens(str(value))
    quote_tokens = _semantic_tokens(quote)
    if not value_tokens:
        return finding("unsupported", "value has no matchable content")

    value_numbers = {token for token in value_tokens if token[0].isdigit()}
    quote_numbers = {token for token in quote_tokens if token[0].isdigit()}
    if not value_numbers.issubset(quote_numbers):
        return finding("unsupported", "value contains a number absent from its quote")
    if _negation_conflict(value_tokens, quote_tokens):
        return finding("unsupported", "value and quote disagree about negation")

    overlap = set(value_tokens) & set(quote_tokens)
    coverage = len(overlap) / len(set(value_tokens))
    if coverage == 1:
        return finding("supported", "all value terms are present in the cited quote")
    if coverage >= 0.5:
        return finding("ambiguous", "quote overlaps the value but does not support every term")
    return finding("unsupported", "quote does not contain enough of the extracted value")


def assess_prescription(rx: Prescription, transcript: Transcript) -> list[GroundingFinding]:
    return [
        find_evidence(path, field, transcript)
        for path, field in rx.iter_fields()
        if field.value is not None
    ]


def apply_grounding(
    rx: Prescription, findings: Iterable[GroundingFinding]
) -> tuple[Prescription, list[Drop]]:
    """Copy a prescription, retaining supported values and flagging the rest."""
    checked = rx.model_copy(deep=True)
    fields = dict(checked.iter_fields())
    drops: list[Drop] = []

    for result in findings:
        field = fields[result.path]
        if field.value is None:
            continue
        if result.status == "unsupported":
            drops.append(Drop(result.path, result.reason, field.value, list(field.evidence)))
            field.value = None
            field.evidence = []
            field.quote = None
            field.flag = "needs_doctor_check"
        elif result.status == "ambiguous":
            field.flag = "needs_doctor_check"

    return checked, drops
