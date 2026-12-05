"""Field-aware numeric checks against each extracted field's supporting quote."""

from __future__ import annotations

from medscribe.grounding.normalizers import (
    Quantity,
    ValidationFinding,
    extract_attribute_quantities,
    extract_duration_quantities,
    extract_quantities,
    frequency_signatures,
    make_finding,
    threshold_signatures,
)
from medscribe.schemas import Field, Prescription

_NUMERIC_ATTRIBUTES = {"strength", "dose", "frequency", "duration", "instructions"}


def _quantity_supported(expected: list[Quantity], source: list[Quantity]) -> bool:
    source_quantities = {(quantity.number, quantity.unit) for quantity in source}
    return all((quantity.number, quantity.unit) in source_quantities for quantity in expected)


def validate_numeric_field(path: str, field: Field, attribute: str) -> ValidationFinding:
    """Check only this field's numeric signature; never borrow a value from another attribute."""
    value = field.value
    evidence = list(field.evidence)
    quote = field.quote
    if value is None:
        return make_finding(
            "numeric", path, None, evidence, quote, "missing", "no value to validate; none inferred"
        )
    if not quote:
        return make_finding(
            "numeric", path, value, evidence, quote, "ambiguous", "numeric quote is unavailable"
        )

    value_thresholds = threshold_signatures(str(value))
    quote_thresholds = threshold_signatures(quote)
    if value_thresholds and not set(value_thresholds).issubset(set(quote_thresholds)):
        return make_finding(
            "numeric",
            path,
            value,
            evidence,
            quote,
            "unsupported",
            "threshold operator, number, or unit differs from the quote",
        )
    if attribute == "instructions" and quote_thresholds and not value_thresholds:
        return make_finding(
            "numeric",
            path,
            value,
            evidence,
            quote,
            "missing",
            "a numeric PRN or clinical threshold is explicit in the quote but omitted; "
            "no threshold inferred",
        )

    if attribute == "frequency":
        value_signatures = frequency_signatures(str(value))
        quote_signatures = frequency_signatures(quote)
        if value_signatures and quote_signatures:
            if set(value_signatures).intersection(quote_signatures):
                return make_finding(
                    "numeric",
                    path,
                    value,
                    evidence,
                    quote,
                    "supported",
                    "frequency count and interval match the quote",
                )
            return make_finding(
                "numeric",
                path,
                value,
                evidence,
                quote,
                "unsupported",
                "frequency count or interval differs from the quote",
            )
        if value_signatures or quote_signatures:
            return make_finding(
                "numeric",
                path,
                value,
                evidence,
                quote,
                "unsupported",
                "frequency pattern is absent from the quote",
            )

    if attribute == "duration":
        expected = extract_duration_quantities(str(value))
        source = extract_duration_quantities(quote)
        if not expected:
            return make_finding(
                "numeric",
                path,
                value,
                evidence,
                quote,
                "ambiguous",
                "duration has no recognized numeric time unit",
            )
    elif attribute in {"dose", "strength"}:
        all_expected = extract_quantities(str(value))
        expected = extract_attribute_quantities(str(value), attribute)
        source = extract_attribute_quantities(quote, attribute)
        if all_expected and not expected:
            return make_finding(
                "numeric",
                path,
                value,
                evidence,
                quote,
                "unsupported",
                f"numeric quantity does not belong to the {attribute} field",
            )
    else:
        expected = extract_quantities(str(value))
        source = extract_quantities(quote)
        if not expected:
            return make_finding(
                "numeric",
                path,
                value,
                evidence,
                quote,
                "supported",
                "field has no numeric detail to validate",
            )

    if _quantity_supported(expected, source):
        return make_finding(
            "numeric",
            path,
            value,
            evidence,
            quote,
            "supported",
            "numeric values and units match the quote",
        )
    return make_finding(
        "numeric",
        path,
        value,
        evidence,
        quote,
        "unsupported",
        "numeric value or unit is absent from this field's quote",
    )


def validate_prescription_numerics(rx: Prescription) -> list[ValidationFinding]:
    findings = []
    for path, field in rx.iter_fields():
        attribute = path.rsplit(".", 1)[-1]
        if path.startswith("medications[") and attribute in _NUMERIC_ATTRIBUTES:
            if field.value is not None:
                findings.append(validate_numeric_field(path, field, attribute))
    return findings
