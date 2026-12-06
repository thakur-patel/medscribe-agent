"""I11b: three narrow fixes to over-strict checks, each with positive and negative pairs.

Positive pairs: correct values the old checks dropped. Negative pairs: values that must still be
dropped. The negatives are written by the fix author, not taken from the dev set.
"""

import pytest

from medscribe.grounding.normalizers import threshold_signatures
from medscribe.llm import FakeLLM
from medscribe.pipeline.c1 import draft_c1
from medscribe.pipeline.evidence_matcher import find_evidence
from medscribe.schemas import Field, Medication, Prescription, Transcript


def _run(line: str, **attributes: str | tuple[str, str]):
    """Run the real C1 path on one doctor line. Each attribute is a value, or (value, quote)."""
    transcript = Transcript.model_validate([{"id": "u01", "speaker": "doctor", "text": line}])

    def field(spec):
        value, quote = (spec, line) if isinstance(spec, str) else spec
        return Field[str](value=value, evidence=["u01"], quote=quote, flag=None).model_dump()

    medication = {"medicine_name": field(("Paracetamol", "Paracetamol"))}
    medication |= {name: field(spec) for name, spec in attributes.items()}
    rx = Prescription(medications=[Medication.model_validate(medication)])
    result = draft_c1(
        transcript, FakeLLM([rx.model_dump_json()]), "{{TRANSCRIPT}}", semantic_verification=False
    )
    kept = result.prescription.medications[0]
    return {name: getattr(kept, name).value for name in attributes}, result


def _kept(line, **attributes):
    return _run(line, **attributes)[0]


# ---- Fix 1: Hindi and Hinglish number words in grounding and numeric checks ------------------

HINGLISH = "Paracetamol 650 mg, ek tablet din mein teen baar, teen din tak lena hai."


def test_hinglish_numbers_are_accepted_when_they_match():
    kept = _kept(HINGLISH, dose="1 tablet", frequency="3 times daily", duration="3 days")
    assert kept == {"dose": "1 tablet", "frequency": "3 times daily", "duration": "3 days"}


def test_hinglish_paanch_din_supports_five_days_and_five_din():
    line = "Cetirizine 10 mg raat ko ek tablet, paanch din."
    assert _kept(line, dose="1 tablet", duration="5 days")["duration"] == "5 days"
    assert _kept(line, duration="5 din")["duration"] == "5 din"


@pytest.mark.parametrize(
    "attribute, wrong",
    [
        ("dose", "2 tablet"),  # ek is 1
        ("dose", "10 tablet"),  # a number that is a prefix of nothing in the quote
        ("frequency", "2 times daily"),  # teen baar is 3
        ("frequency", "4 times daily"),
        ("duration", "5 days"),  # teen din is 3
        ("duration", "30 days"),
        ("duration", "13 days"),
    ],
)
def test_hinglish_wrong_number_is_still_dropped(attribute, wrong):
    assert _kept(HINGLISH, **{attribute: wrong})[attribute] is None


def test_hinglish_wrong_unit_is_still_dropped():
    # "teen din" is days; hours or weeks must not be accepted.
    assert _kept(HINGLISH, duration="3 weeks")["duration"] is None
    assert _kept(HINGLISH, duration="3 hours")["duration"] is None


def test_hinglish_word_without_a_count_unit_is_not_a_number():
    line = "Paracetamol 650 mg lena hai. Ek baat suniye, teen se zyada dawai nahi."
    # "ek baat" and "teen se" have no count unit after the word, so no number is read.
    assert _kept(line, dose="1 tablet")["dose"] is None
    assert _kept(line, duration="3 days")["duration"] is None


@pytest.mark.parametrize(
    "line, attribute, value",
    [
        ("Do you take paracetamol every day, and how long?", "duration", "2 days"),
        ("Please do tablet counts at home, paracetamol is fine.", "dose", "2 tablet"),
        ("The teen wants paracetamol, one day only.", "duration", "3 days"),
        ("Mr Das was given paracetamol, he did not say how much.", "dose", "10 tablet"),
        ("Paracetamol, char marks on the pill box.", "dose", "4 tablet"),
        ("Paracetamol. Do not take more than needed.", "dose", "2 tablet"),
        ("Do tablet counts, teen tablet daily.", "dose", "3 tablet"),
    ],
)
def test_english_do_teen_das_char_are_not_numbers(line, attribute, value):
    assert _kept(line, **{attribute: value})[attribute] is None


def test_unambiguous_hinglish_number_needs_to_be_in_the_cited_quote():
    # The doctor says "teen din" but the model cites a different part of the line as its quote.
    line = "Paracetamol 650 mg, teen din tak lena hai."
    kept = _kept(line, duration=("3 days", "Paracetamol 650 mg"))
    assert kept["duration"] is None


def test_invented_number_in_hinglish_line_is_flagged_and_dropped():
    # Nothing in the line says 7 or seven. The model made it up.
    kept = _kept(HINGLISH, duration="7 days", dose="7 tablet", frequency="7 times daily")
    assert kept == {"duration": None, "dose": None, "frequency": None}


def test_invented_number_in_english_line_is_still_dropped():
    line = "Take paracetamol 650 mg, one tablet three times a day for three days."
    kept = _kept(line, duration="9 days", frequency="8 times daily", dose="6 tablet")
    assert kept == {"duration": None, "frequency": None, "dose": None}


def test_grounding_reason_for_a_wrong_hinglish_number():
    transcript = Transcript.model_validate([{"id": "u01", "speaker": "doctor", "text": HINGLISH}])
    field = Field[str](value="5 days", evidence=["u01"], quote="teen din tak", flag=None)
    finding = find_evidence("medications[0].duration", field, transcript)
    assert finding.status == "unsupported"
    assert "number absent" in finding.reason


# ---- Fix 2: "up to N times a day" is a frequency cap, not a threshold -------------------------


@pytest.mark.parametrize(
    "text",
    [
        "up to three times a day",
        "Up to 3 times a day",
        "up to four times per week",
        "at most 2 times a day",
        "up to 3 times daily",
    ],
)
def test_frequency_cap_is_not_a_threshold(text):
    assert threshold_signatures(text) == []


@pytest.mark.parametrize(
    "text",
    [
        "above 100",
        "if temperature is more than 100",
        "when temperature is above 100 F",
        "up to 100 F",  # a temperature cap
        "up to 3 days",  # a duration cap is not a count per period
        "at most 3 tablets",
        "more than 3 times a day",  # only "up to" and "at most" are admitted
        "above 3 times a day",
        "less than 3 times a day",
        "up to 3 times",  # no period, so not a frequency phrase
    ],
)
def test_real_thresholds_are_still_thresholds(text):
    assert threshold_signatures(text) != []


def test_up_to_three_times_a_day_survives_in_frequency():
    line = "Take one tablet up to three times a day, only when the temperature is above 100."
    assert _kept(line, frequency="Up to three times a day")["frequency"] is not None


@pytest.mark.parametrize(
    "value",
    [
        "above 100",  # a threshold dressed as a frequency
        "if temperature is more than 100",
        "when temperature is above 100 F",
        "up to 100 F",
    ],
)
def test_threshold_in_frequency_is_still_dropped(value):
    line = "Take one tablet up to three times a day, only when the temperature is above 100 F."
    quote = line
    assert _kept(line, frequency=(value, quote))["frequency"] is None


def test_wrong_cap_count_is_still_dropped():
    line = "Take one tablet up to three times a day."
    assert _kept(line, frequency="Up to five times a day")["frequency"] is None


# ---- Fix 3: "glass" is a dose unit, strengths and counts are not ------------------------------


def test_one_glass_is_a_valid_dose():
    line = "Take ORS, one glass after each loose stool."
    assert _kept(line, dose="one glass")["dose"] == "one glass"
    assert _kept(line, dose="1 glass")["dose"] == "1 glass"


@pytest.mark.parametrize(
    "value",
    [
        "2 glass",  # wrong number
        "one cup",  # a unit that is not in the quote
        "5 days",  # a duration
        "2 times",  # a frequency count
        "5 %",  # a percent has no dose unit
    ],
)
def test_wrong_glass_or_non_dose_quantity_is_still_dropped(value):
    line = "Take ORS, one glass after each loose stool, for five days, 5 % solution."
    assert _kept(line, dose=value)["dose"] is None


def test_strength_text_is_still_not_a_dose_when_its_number_is_wrong():
    line = "Take paracetamol 500 mg, one tablet twice daily."
    assert _kept(line, dose="650 mg")["dose"] is None
    assert _kept(line, dose="1 tablet")["dose"] == "1 tablet"
