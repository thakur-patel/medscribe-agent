"""Small, conservative normalizers shared by numeric and field validators."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

ValidationStatus = Literal["supported", "ambiguous", "unsupported", "missing"]

_TOKEN = re.compile(r"\d+(?:\.\d+)?|[a-z]+", re.IGNORECASE)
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
# Hindi and Hinglish number words. A word counts only when a count unit follows it directly
# ("ek tablet", "teen baar", "paanch din"), so "do" in "what do you take" is never read as 2.
# "do", "teen" and "panch" are also English words or names, so they accept Hindi units only.
# Left out on purpose: "char" (burnt), "che"/"chhe" (common fragments), "pal" (friend, moment),
# "das" (German "the", and a common surname). Anything not listed is not read as a number.
HINDI_NUMBER_WORDS = {
    "ek": 1,
    "do": 2,
    "teen": 3,
    "chaar": 4,
    "paanch": 5,
    "panch": 5,
    "saat": 7,
    "aath": 8,
    "nau": 9,
    "dus": 10,
}
HINDI_COUNT_UNITS = {
    "din": "day",
    "baar": "time",
    "hafta": "week",
    "hafte": "week",
    "mahina": "month",
    "mahine": "month",
    "ghanta": "hour",
    "ghante": "hour",
    "goli": "goli",
    "goliyan": "goli",
    "chammach": "chammach",
    "chamach": "chammach",
    "boond": "drop",
}
# English dosage-form words, accepted after a Hindi number word that is not also an English word.
_ENGLISH_FORM_UNITS = {"tablet", "capsule", "glass", "puff"}
# Hindi number words that are also English words or common names. They need a Hindi unit.
_COLLIDING_NUMBER_WORDS = {"do", "teen", "panch"}
_UNITS = {
    "glass": "glass",
    "glasses": "glass",
    "din": "day",
    "baar": "time",
    "hafta": "week",
    "hafte": "week",
    "mahina": "month",
    "mahine": "month",
    "ghanta": "hour",
    "ghante": "hour",
    "g": "g",
    "gram": "g",
    "grams": "g",
    "kg": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "mcg": "mcg",
    "microgram": "mcg",
    "micrograms": "mcg",
    "mg": "mg",
    "milligram": "mg",
    "milligrams": "mg",
    "ml": "ml",
    "milliliter": "ml",
    "milliliters": "ml",
    "millilitre": "ml",
    "millilitres": "ml",
    "tablet": "tablet",
    "tablets": "tablet",
    "tab": "tablet",
    "tabs": "tablet",
    "capsule": "capsule",
    "capsules": "capsule",
    "drop": "drop",
    "drops": "drop",
    "puff": "puff",
    "puffs": "puff",
    "unit": "unit",
    "units": "unit",
    "time": "time",
    "times": "time",
    "day": "day",
    "days": "day",
    "week": "week",
    "weeks": "week",
    "month": "month",
    "months": "month",
    "hour": "hour",
    "hours": "hour",
    "hr": "hour",
    "hrs": "hour",
    "minute": "minute",
    "minutes": "minute",
    "min": "minute",
    "mins": "minute",
    "f": "fahrenheit",
    "fahrenheit": "fahrenheit",
    "c": "celsius",
    "celsius": "celsius",
}
_TEMPORAL_UNITS = {"day", "week", "month", "hour", "minute"}
_STRENGTH_UNITS = {"g", "kg", "mcg", "mg", "ml"}
# "glass" was added for ORS ("one glass"). Percent is still not a dose unit, and a mass such as
# "500 mg" is still rejected as a dose by the field check on strength text.
_DOSE_UNITS = _STRENGTH_UNITS | {"tablet", "capsule", "drop", "puff", "unit", "glass"}
_THRESHOLD_OPERATORS = {
    "above": "gt",
    "over": "gt",
    "more than": "gt",
    "greater than": "gt",
    "below": "lt",
    "under": "lt",
    "less than": "lt",
    "at least": "gte",
    "no less than": "gte",
    "at most": "lte",
    "no more than": "lte",
    "up to": "lte",
    ">": "gt",
    ">=": "gte",
    "<": "lt",
    "<=": "lte",
}


# "up to" and "at most" followed by "N times a day/per week/daily" cap a frequency. They are
# not a clinical threshold such as "above 100". Other operators and other units stay thresholds.
_CAP_OPERATORS = {"up to", "at most"}
_COUNT_PER_PERIOD = re.compile(r"\s*times?\s+(?:a|per)\s+(?:day|week|month)\b|\s*times?\s+daily\b")


@dataclass(frozen=True)
class Quantity:
    number: str
    unit: str | None


@dataclass(frozen=True)
class ValidationFinding:
    stage: str
    field: str
    value: object | None
    evidence: list[str]
    quote: str | None
    status: ValidationStatus
    reason: str

    def to_dict(self) -> dict:
        return {
            "stage": self.stage,
            "field": self.field,
            "value": self.value,
            "evidence": self.evidence,
            "quote": self.quote,
            "status": self.status,
            "reason": self.reason,
        }


def _tokens(text: str) -> list[str]:
    return [token.casefold() for token in _TOKEN.findall(text)]


def hindi_number_at(tokens: list[str], index: int) -> int | None:
    """Value of a Hindi number word at `index`, only if a count unit follows it directly."""
    word = tokens[index]
    number = HINDI_NUMBER_WORDS.get(word)
    if number is None or index + 1 >= len(tokens):
        return None
    unit = tokens[index + 1]
    if unit in HINDI_COUNT_UNITS:
        return number
    # "do tablet" is plausible English, so only words that are not English may take "tablet".
    if unit in _ENGLISH_FORM_UNITS and word not in _COLLIDING_NUMBER_WORDS:
        return number
    return None


def _number_at(tokens: list[str], index: int) -> tuple[str | None, int]:
    token = tokens[index]
    if re.fullmatch(r"\d+(?:\.\d+)?", token):
        return token.rstrip("0").rstrip(".") if "." in token else token, index + 1
    number = _NUMBER_WORDS.get(token)
    if number is None:
        hindi = hindi_number_at(tokens, index)
        return (str(hindi), index + 1) if hindi is not None else (None, index + 1)
    if number in {20, 30, 40, 50, 60, 70, 80, 90} and index + 1 < len(tokens):
        unit = _NUMBER_WORDS.get(tokens[index + 1])
        if unit is not None and 1 <= unit <= 9:
            return str(number + unit), index + 2
    return str(number), index + 1


def normalize_number_words(text: str) -> str:
    tokens = _tokens(text)
    normalized: list[str] = []
    index = 0
    while index < len(tokens):
        number, next_index = _number_at(tokens, index)
        if number is None:
            normalized.append(tokens[index])
            index += 1
        else:
            normalized.append(number)
            index = next_index
    return " ".join(normalized)


def normalize_unit(unit: str | None) -> str | None:
    if unit is None:
        return None
    return _UNITS.get(unit.casefold(), unit.casefold())


def extract_quantities(text: str) -> list[Quantity]:
    tokens = _tokens(text)
    quantities: list[Quantity] = []
    index = 0
    while index < len(tokens):
        number, next_index = _number_at(tokens, index)
        if number is None:
            index += 1
            continue
        unit_index = next_index
        while unit_index < len(tokens) and tokens[unit_index] in {"a", "an", "per", "of"}:
            unit_index += 1
        unit = normalize_unit(tokens[unit_index]) if unit_index < len(tokens) else None
        if unit not in set(_UNITS.values()):
            unit = None
        quantities.append(Quantity(number, unit))
        index = next_index
    return quantities


def extract_attribute_quantities(text: str, attribute: str) -> list[Quantity]:
    """Return quantities that can belong to a medication strength or administered dose."""
    quantities = extract_quantities(text)
    if attribute == "strength":
        return [quantity for quantity in quantities if quantity.unit in _STRENGTH_UNITS]
    if attribute == "dose":
        return [quantity for quantity in quantities if quantity.unit in _DOSE_UNITS]
    return quantities


def extract_duration_quantities(text: str) -> list[Quantity]:
    tokens = _tokens(text)
    durations: list[Quantity] = []
    for index, token in enumerate(tokens):
        unit = normalize_unit(token)
        if unit not in _TEMPORAL_UNITS or index == 0:
            continue
        number, _ = _number_at(tokens, index - 1)
        if number is None:
            continue
        previous = tokens[index - 2] if index > 1 else ""
        if previous in {"a", "per", "every", "each", "time", "times"}:
            continue
        durations.append(Quantity(number, unit))
    return durations


def frequency_signatures(text: str) -> list[str]:
    normalized = normalize_number_words(text)
    normalized = re.sub(r"\bdaily\b", "per day", normalized)
    normalized = re.sub(r"\bweekly\b", "per week", normalized)
    normalized = re.sub(r"\bmonthly\b", "per month", normalized)
    signatures: list[str] = []

    interval_pattern = re.compile(r"\bevery\s+(\d+)\s+(hour|day|week|month)s?\b")
    for match in interval_pattern.finditer(normalized):
        signatures.append(f"interval:{match.group(1)}:{match.group(2)}")

    period_pattern = re.compile(
        r"\b(?:(up to)\s+)?(\d+)\s*(?:times?\s*)?(?:a|per)\s*(day|week|month)\b"
    )
    for match in period_pattern.finditer(normalized):
        limit = "up-to:" if match.group(1) else ""
        signatures.append(f"period:{limit}{match.group(2)}:{match.group(3)}")

    # Hinglish "din mein teen baar" or "teen baar din mein" means "3 times a day".
    for match in re.finditer(
        r"\bdin\s+mein\s+(\d+)\s+baar\b|\b(\d+)\s+baar\s+din\s+mein\b", normalized
    ):
        signatures.append(f"period:{match.group(1) or match.group(2)}:day")

    if re.search(r"\b(?:at night|at bedtime|once at night)\b", normalized):
        signatures.append("period:1:day:night")
    elif re.search(r"\b(?:in the morning|once in the morning)\b", normalized):
        signatures.append("period:1:day:morning")

    if not signatures:
        event = re.search(r"\bafter\s+(?:each|every)\s+([a-z ]+)", normalized)
        if event:
            signatures.append(f"event:{event.group(1).strip()}")
        elif re.search(
            r"\b(?:as needed|as required|if needed|when needed|"
            r"if required|when required|prn|sos)\b",
            normalized,
        ):
            condition = next(
                (
                    term
                    for term in ("fever", "pain", "nausea", "vomiting", "itching")
                    if term in normalized
                ),
                "",
            )
            signatures.append(f"prn:{condition}")

    return list(dict.fromkeys(signatures))


def threshold_signatures(text: str) -> list[tuple[str, str, str | None]]:
    raw = re.findall(r">=|<=|>|<|\d+(?:\.\d+)?|[a-z]+", text.casefold())
    normalized_tokens: list[str] = []
    index = 0
    while index < len(raw):
        number, next_index = _number_at(raw, index)
        if number is None:
            normalized_tokens.append(raw[index])
            index += 1
        else:
            normalized_tokens.append(number)
            index = next_index
    normalized = " ".join(normalized_tokens)
    operator_pattern = "|".join(
        re.escape(operator) for operator in sorted(_THRESHOLD_OPERATORS, key=len, reverse=True)
    )
    pattern = re.compile(
        rf"(?<![a-z])(?P<operator>{operator_pattern})\s*(?P<number>\d+(?:\.\d+)?)"
        rf"\s*(?P<unit>fahrenheit|celsius|f|c)?\b"
    )
    signatures = []
    for match in pattern.finditer(normalized):
        if match.group("operator") in _CAP_OPERATORS and _COUNT_PER_PERIOD.match(
            normalized[match.end("number") :]
        ):
            continue  # "up to 3 times a day" caps how often to take it. It is a frequency.
        signatures.append(
            (
                _THRESHOLD_OPERATORS[match.group("operator")],
                match.group("number"),
                normalize_unit(match.group("unit")),
            )
        )
    return signatures


def make_finding(
    stage: str,
    field: str,
    value: object | None,
    evidence: list[str],
    quote: str | None,
    status: ValidationStatus,
    reason: str,
) -> ValidationFinding:
    return ValidationFinding(stage, field, value, list(evidence), quote, status, reason)
