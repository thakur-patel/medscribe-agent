import pytest

from medscribe.grounding.numeric_validator import validate_numeric_field
from medscribe.schemas import Field


def _field(value, quote):
    return Field[str](value=value, evidence=["u01"], quote=quote, flag=None)


def test_correct_strength_dose_frequency_and_duration_pass():
    quote = "Take paracetamol 500 mg, one tablet twice daily for five days."

    checks = [
        validate_numeric_field("strength", _field("500 mg", quote), "strength"),
        validate_numeric_field("dose", _field("1 tablet", quote), "dose"),
        validate_numeric_field("frequency", _field("twice daily", quote), "frequency"),
        validate_numeric_field("duration", _field("5 days", quote), "duration"),
    ]

    assert [check.status for check in checks] == ["supported"] * 4


def test_wrong_strength_unit_dose_frequency_and_duration_are_flagged():
    quote = "Take paracetamol 500 mg, one tablet twice daily for five days."

    checks = [
        validate_numeric_field("strength", _field("500 ml", quote), "strength"),
        validate_numeric_field("dose", _field("2 tablets", quote), "dose"),
        validate_numeric_field("frequency", _field("three times daily", quote), "frequency"),
        validate_numeric_field("duration", _field("7 days", quote), "duration"),
    ]

    assert [check.status for check in checks] == ["unsupported"] * 4


@pytest.mark.parametrize("attribute", ["dose", "strength"])
def test_duration_quantity_cannot_support_dose_or_strength(attribute):
    quote = "Take paracetamol 500 mg twice daily for five days."

    finding = validate_numeric_field(
        attribute,
        _field("5 days", quote),
        attribute,
    )

    assert finding.status == "unsupported"


def test_frequency_count_cannot_support_dose():
    quote = "Take paracetamol 500 mg twice daily for five days."

    finding = validate_numeric_field("dose", _field("2 times", quote), "dose")

    assert finding.status == "unsupported"


def test_dosage_form_cannot_support_strength():
    quote = "Take one tablet twice daily for five days."

    finding = validate_numeric_field("strength", _field("1 tablet", quote), "strength")

    assert finding.status == "unsupported"


def test_frequency_interval_and_prn_threshold_are_checked():
    quote = "Take one tablet every six hours only if temperature is above 100 F."

    frequency = validate_numeric_field("frequency", _field("every four hours", quote), "frequency")
    threshold = validate_numeric_field(
        "instructions", _field("only if temperature is above 102 F", quote), "instructions"
    )

    assert frequency.status == "unsupported"
    assert threshold.status == "unsupported"


def test_temperature_threshold_symbols_are_normalized():
    quote = "Use paracetamol only if temperature is > 100 F."

    matching = validate_numeric_field(
        "instructions", _field("Only if temperature is above 100 F", quote), "instructions"
    )
    mismatch = validate_numeric_field(
        "instructions", _field("Only if temperature is < 100 F", quote), "instructions"
    )

    assert matching.status == "supported"
    assert mismatch.status == "unsupported"


def test_missing_duration_is_not_filled_or_inferred():
    result = validate_numeric_field("duration", Field[str](value=None, flag="missing"), "duration")

    assert result.status == "missing"
    assert result.value is None


def test_explicit_threshold_omitted_from_instructions_is_reported():
    quote = "Take paracetamol as needed if temperature is above 100 F."

    finding = validate_numeric_field("instructions", _field("As needed", quote), "instructions")

    assert finding.status == "missing"
    assert finding.value == "As needed"
