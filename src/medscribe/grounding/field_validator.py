"""Check medication attribute placement and preserve explicit uncertainty."""

from __future__ import annotations

import re

from medscribe.grounding.normalizers import (
    ValidationFinding,
    extract_duration_quantities,
    frequency_signatures,
    make_finding,
    threshold_signatures,
)
from medscribe.schemas import Medication, Prescription, Transcript

_FOOD_INSTRUCTION = re.compile(r"\b(?:before|after|with)\s+(?:a\s+)?(?:food|meal|meals|eating)\b")
_CONDITION = re.compile(
    r"\b(?:only\s+)?(?:if|when)\b|\b(?:as needed|as required|if required|when required|prn|sos)\b"
)
_ROUTES = {
    "oral": re.compile(r"\b(?:oral|orally|by mouth)\b"),
    "nasal": re.compile(r"\b(?:nasal|intranasal)\b"),
    "topical": re.compile(r"\b(?:topical|topically|apply to the skin)\b"),
    "inhaled": re.compile(r"\b(?:inhaled|inhale|inhalation)\b"),
    "intravenous": re.compile(r"\b(?:intravenous|intravenously|iv)\b"),
    "intramuscular": re.compile(r"\b(?:intramuscular|intramuscularly|im)\b"),
}
_UNCERTAINTY = re.compile(
    r"\b(?:suspected|suspect|likely|probable|possibly|possible|may be|might be)\b"
)
_PRIOR_MEDICATION = (
    re.compile(r"\b(?:have|has|had)\s+taken\b", re.IGNORECASE),
    re.compile(
        r"\b(?:used|took)\b.*\b(?:before|previously|last\s+(?:week|month|year|time))\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bpreviously\s+(?:used|took|taken|was taking)\b", re.IGNORECASE),
    re.compile(r"\blast time\b.*\b(?:helped|worked)\b", re.IGNORECASE),
)
_MEDICATION_ATTRIBUTES = (
    "medicine_name",
    "strength",
    "dose",
    "frequency",
    "duration",
    "route",
    "instructions",
)
_STATUS_PRIORITY = {"supported": 0, "missing": 1, "ambiguous": 2, "unsupported": 3}


def _route_mentions(text: str) -> set[str]:
    return {route for route, pattern in _ROUTES.items() if pattern.search(text.casefold())}


def _medication_lines(medication: Medication, transcript: Transcript):
    lines_by_id = transcript.by_id()
    cited_ids = {
        line_id
        for attribute in _MEDICATION_ATTRIBUTES
        for line_id in getattr(medication, attribute).evidence
    }
    lines = [lines_by_id[line_id] for line_id in cited_ids if line_id in lines_by_id]

    name = medication.medicine_name.value
    if name:
        name_tokens = re.findall(r"[a-z0-9]+", name.casefold())
        for line in transcript.lines:
            line_tokens = re.findall(r"[a-z0-9]+", line.text.casefold())
            if name_tokens and all(token in line_tokens for token in name_tokens):
                if line not in lines:
                    lines.append(line)
    return lines


def _add_finding(
    findings: dict[str, ValidationFinding],
    path: str,
    value: object | None,
    evidence: list[str],
    quote: str | None,
    status: str,
    reason: str,
) -> None:
    current = findings.get(path)
    if current and _STATUS_PRIORITY[current.status] > _STATUS_PRIORITY[status]:
        return
    if current and current.status == status and reason not in current.reason:
        reason = f"{current.reason}; {reason}"
    findings[path] = make_finding("field", path, value, evidence, quote, status, reason)


def _base_field_findings(
    medication: Medication, index: int, findings: dict[str, ValidationFinding]
) -> None:
    for attribute in _MEDICATION_ATTRIBUTES:
        field = getattr(medication, attribute)
        path = f"medications[{index}].{attribute}"
        if field.value is None:
            _add_finding(
                findings,
                path,
                None,
                list(field.evidence),
                field.quote,
                "missing",
                "value is absent; no medication detail was inferred",
            )
        else:
            _add_finding(
                findings,
                path,
                field.value,
                list(field.evidence),
                field.quote,
                "supported",
                "no field-placement conflict detected",
            )


def _validate_medication(
    medication: Medication,
    index: int,
    transcript: Transcript,
    findings: dict[str, ValidationFinding],
) -> None:
    _base_field_findings(medication, index, findings)
    related_lines = _medication_lines(medication, transcript)
    related_text = " ".join(line.text for line in related_lines)

    frequency = medication.frequency
    if frequency.value is not None:
        frequency_text = str(frequency.value)
        path = f"medications[{index}].frequency"
        if _FOOD_INSTRUCTION.search(frequency_text):
            _add_finding(
                findings,
                path,
                frequency.value,
                list(frequency.evidence),
                frequency.quote,
                "unsupported",
                "meal timing is assigned to frequency; keep it in instructions",
            )
        if threshold_signatures(frequency_text):
            _add_finding(
                findings,
                path,
                frequency.value,
                list(frequency.evidence),
                frequency.quote,
                "unsupported",
                "a numeric threshold is assigned to frequency",
            )
        regular_frequency = any(
            signature.startswith(("period:", "interval:"))
            for signature in frequency_signatures(frequency_text)
        )
        if regular_frequency and _CONDITION.search(frequency_text):
            _add_finding(
                findings,
                path,
                frequency.value,
                list(frequency.evidence),
                frequency.quote,
                "unsupported",
                "regular frequency is mixed with a PRN condition",
            )

    for attribute in ("dose", "instructions"):
        field = getattr(medication, attribute)
        if field.value is None:
            continue
        text = str(field.value)
        path = f"medications[{index}].{attribute}"
        if attribute == "dose" and frequency_signatures(text):
            _add_finding(
                findings,
                path,
                field.value,
                list(field.evidence),
                field.quote,
                "unsupported",
                "frequency information is assigned to dose",
            )
        if attribute == "dose" and threshold_signatures(text):
            _add_finding(
                findings,
                path,
                field.value,
                list(field.evidence),
                field.quote,
                "unsupported",
                "a PRN or clinical threshold is assigned to dose",
            )
        if attribute == "instructions" and frequency_signatures(text):
            _add_finding(
                findings,
                path,
                field.value,
                list(field.evidence),
                field.quote,
                "unsupported",
                "frequency information is assigned to instructions",
            )
        if attribute == "instructions" and extract_duration_quantities(text):
            _add_finding(
                findings,
                path,
                field.value,
                list(field.evidence),
                field.quote,
                "ambiguous",
                "duration information is mixed into instructions",
            )

    instructions = medication.instructions
    if instructions.value is None:
        threshold_lines = [line for line in related_lines if threshold_signatures(line.text)]
        if threshold_lines:
            _add_finding(
                findings,
                f"medications[{index}].instructions",
                None,
                [line.id for line in threshold_lines],
                threshold_lines[0].text,
                "missing",
                "a PRN or clinical threshold is explicit but was not extracted; "
                "no threshold inferred",
            )

    route = medication.route
    route_mentions = _route_mentions(related_text)
    route_path = f"medications[{index}].route"
    if route.value is None:
        if route_mentions:
            source_lines = [line for line in related_lines if _route_mentions(line.text)]
            _add_finding(
                findings,
                route_path,
                None,
                [line.id for line in source_lines],
                source_lines[0].text if source_lines else None,
                "missing",
                "route is explicit in the transcript but was not extracted; no route inferred",
            )
    else:
        expected_routes = _route_mentions(str(route.value))
        if not expected_routes.intersection(route_mentions):
            _add_finding(
                findings,
                route_path,
                route.value,
                list(route.evidence),
                route.quote,
                "unsupported",
                "route value is not explicitly supported by this medication's transcript lines",
            )

    duration = medication.duration
    if duration.value is None:
        duration_lines = [line for line in related_lines if extract_duration_quantities(line.text)]
        if duration_lines:
            _add_finding(
                findings,
                f"medications[{index}].duration",
                None,
                [line.id for line in duration_lines],
                duration_lines[0].text,
                "missing",
                "duration is explicit in the transcript but was not extracted; "
                "no duration inferred",
            )


def _validate_allergies(
    prescription: Prescription,
    transcript: Transcript,
    findings: dict[str, ValidationFinding],
) -> None:
    lines = transcript.by_id()
    for index, allergy in enumerate(prescription.allergies):
        if allergy.value is None:
            continue
        source = " ".join(
            [allergy.quote or ""]
            + [lines[line_id].text for line_id in allergy.evidence if line_id in lines]
        )
        source_uncertain = bool(_UNCERTAINTY.search(source))
        value_uncertain = bool(_UNCERTAINTY.search(str(allergy.value)))
        if source_uncertain and not value_uncertain:
            status = "unsupported"
            reason = (
                "source describes a suspected allergy but the extracted value "
                "states it as confirmed"
            )
        elif value_uncertain and not source_uncertain:
            status = "ambiguous"
            reason = "uncertainty was added to an allergy not described as uncertain in the source"
        else:
            status = "supported"
            reason = "allergy certainty matches the cited source"
        path = f"allergies[{index}]"
        _add_finding(
            findings,
            path,
            allergy.value,
            list(allergy.evidence),
            allergy.quote,
            status,
            reason,
        )


def _validate_medication_history(
    prescription: Prescription,
    transcript: Transcript,
    findings: dict[str, ValidationFinding],
) -> None:
    if any(field.value is not None for field in prescription.medication_history):
        return
    for line in transcript.lines:
        if any(pattern.search(line.text) for pattern in _PRIOR_MEDICATION):
            _add_finding(
                findings,
                "medication_history",
                None,
                [line.id],
                line.text,
                "missing",
                "prior medication use is mentioned but not extracted; "
                "no medication history inferred",
            )


def validate_medication_fields(
    prescription: Prescription, transcript: Transcript
) -> list[ValidationFinding]:
    findings: dict[str, ValidationFinding] = {}
    for index, medication in enumerate(prescription.medications):
        _validate_medication(medication, index, transcript, findings)
    _validate_allergies(prescription, transcript, findings)
    _validate_medication_history(prescription, transcript, findings)
    return list(findings.values())
