from medscribe.llm import FakeLLM
from medscribe.pipeline.c1 import draft_c1
from medscribe.pipeline.evidence_matcher import apply_grounding, find_evidence
from medscribe.schemas import Field, Prescription, Transcript


def _transcript(text="Take two tablets twice a day after meals."):
    return Transcript.model_validate([{"id": "u01", "speaker": "doctor", "text": text}])


def test_finds_supporting_quote_and_normalizes_frequency_words():
    field = Field[str](
        value="2 tablets twice daily",
        evidence=["u01"],
        quote="two tablets twice a day",
        flag=None,
    )

    result = find_evidence("medications[0].dose", field, _transcript())

    assert result.status == "supported"
    assert result.matching_evidence == ["u01"]


def test_missing_or_misquoted_evidence_is_unsupported():
    transcript = _transcript()
    no_quote = Field[str](value="two tablets", evidence=["u01"], flag=None)
    wrong_quote = Field[str](value="two tablets", evidence=["u01"], quote="one tablet", flag=None)

    assert find_evidence("dose", no_quote, transcript).status == "unsupported"
    assert find_evidence("dose", wrong_quote, transcript).status == "unsupported"


def test_conflicting_number_or_negation_is_unsupported():
    transcript = _transcript("Take twice a day. No lip swelling.")
    wrong_number = Field[str](
        value="three times daily", evidence=["u01"], quote="twice a day", flag=None
    )
    contradicted = Field[str](
        value="lip swelling", evidence=["u01"], quote="No lip swelling.", flag=None
    )

    assert find_evidence("frequency", wrong_number, transcript).status == "unsupported"
    assert (
        find_evidence("examination_findings[0]", contradicted, transcript).status == "unsupported"
    )


def test_partial_semantic_support_is_ambiguous():
    field = Field[str](
        value="Cashews suspected",
        evidence=["u01"],
        quote="likely an allergy to cashews",
        flag=None,
    )

    result = find_evidence(
        "allergies[0]", field, _transcript("This is likely an allergy to cashews.")
    )

    assert result.status == "ambiguous"


def test_apply_grounding_preserves_raw_and_flags_unsupported_values():
    raw = Prescription.model_validate(
        {
            "follow_up": {
                "value": "Return in seven days",
                "evidence": ["u01"],
                "quote": "Return in three days.",
                "flag": None,
            }
        }
    )
    finding = find_evidence("follow_up", raw.follow_up, _transcript("Return in three days."))

    checked, drops = apply_grounding(raw, [finding])

    assert raw.follow_up.value == "Return in seven days"
    assert checked.follow_up.value is None
    assert checked.follow_up.flag == "needs_doctor_check"
    assert checked.follow_up.quote is None
    assert [drop.path for drop in drops] == ["follow_up"]


def test_c1_draft_keeps_raw_and_reports_grounding_drop():
    transcript = _transcript("Return in three days.")
    raw = Prescription.model_validate(
        {
            "follow_up": {
                "value": "Return in seven days",
                "evidence": ["u01"],
                "quote": "Return in three days.",
                "flag": None,
            }
        }
    )

    result = draft_c1(transcript, FakeLLM([raw.model_dump_json()]), "{{TRANSCRIPT}}")

    assert result.ok
    assert result.raw_prescription.follow_up.value == "Return in seven days"
    assert result.prescription.follow_up.value is None
    assert result.prescription.follow_up.flag == "needs_doctor_check"
    assert result.grounding_report[0]["status"] == "unsupported"
    assert result.summary()["pipeline"] == "c1"


def test_c1_prompt_hopi_example_is_supported_by_its_quote():
    # The HOPI example in c1_extract v3 must pass the exact-quote grounding check,
    # so the prompt never teaches a value that the grounder would drop.
    line = "I get breathless when climbing stairs. Over the last three days it has become worse."
    transcript = Transcript.model_validate([{"id": "x09", "speaker": "patient", "text": line}])
    field = Field[str](
        value="Breathless when climbing stairs, worse over the last 3 days",
        evidence=["x09"],
        quote=line,
        flag=None,
    )
    finding = find_evidence("history_of_present_illness", field, transcript)
    assert finding.status == "supported", finding.reason
