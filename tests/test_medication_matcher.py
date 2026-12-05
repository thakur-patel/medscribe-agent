import pytest

from medscribe.grounding.medication_matcher import (
    extract_medication_mentions,
    match_exact,
    match_fuzzy_candidates,
    normalize_medication_name,
    validate_medication_entity,
)
from medscribe.llm import FakeLLM
from medscribe.pipeline.c0 import draft as draft_c0
from medscribe.pipeline.c1 import draft_c1
from medscribe.schemas import Medication, Prescription, Transcript


def _transcript(*lines):
    return Transcript.model_validate(
        [
            {"id": f"u{index:02}", "speaker": speaker, "text": text}
            for index, (speaker, text) in enumerate(lines, start=1)
        ]
    )


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("  ParaCetamol ", "paracetamol"),
        ("Co-amoxiclav", "co amoxiclav"),
        ("Aspirin, 81mg", "aspirin 81mg"),
        ("", ""),
    ],
)
def test_normalize_medication_name(name, expected):
    assert normalize_medication_name(name) == expected


def test_exact_match_is_supported_and_includes_transcript_evidence():
    transcript = _transcript(("doctor", "Take Paracetamol 500 mg."))

    finding = validate_medication_entity("Paracetamol", transcript)

    assert finding.status == "supported"
    assert finding.matching_mention.name == "Paracetamol"
    assert finding.evidence == ["u01"]
    assert finding.quote == "Take Paracetamol 500 mg."


def test_matching_ignores_case_whitespace_and_punctuation():
    transcript = _transcript(("doctor", "Prescribe co-amoxiclav."))
    mentions = extract_medication_mentions(transcript)

    assert match_exact("  CO   AMOXICLAV! ", mentions)
    assert validate_medication_entity("co amoxiclav", transcript).status == "supported"


def test_minor_spelling_difference_is_ambiguous_never_corrected():
    transcript = _transcript(("doctor", "Take Ibuprofen 400 mg."))
    mentions = extract_medication_mentions(transcript)

    candidates = match_fuzzy_candidates("Ibuprofn", mentions)
    finding = validate_medication_entity("Ibuprofn", transcript)

    assert finding.status == "ambiguous"
    assert candidates[0].mention.name == "Ibuprofen"
    assert finding.matching_mention is None
    assert finding.candidates
    assert finding.candidates[0].mention.name == "Ibuprofen"
    assert finding.to_dict()["candidates"][0]["score"] >= 75


def test_multiple_similar_candidate_names_are_ambiguous():
    transcript = _transcript(("doctor", "Metformin and Metformix are listed in the history."))

    finding = validate_medication_entity("Metformi", transcript)

    assert finding.status == "ambiguous"
    assert {candidate.mention.name for candidate in finding.candidates} >= {
        "Metformin",
        "Metformix",
    }


def test_absent_medication_is_unsupported():
    transcript = _transcript(("doctor", "No medicine mentioned today."))

    finding = validate_medication_entity("Amoxicillin", transcript)

    assert finding.status == "unsupported"
    assert finding.evidence == []
    assert finding.candidates == []


def test_multiple_medicines_are_matched_independently():
    transcript = _transcript(("doctor", "Take Paracetamol and Ibuprofen."))
    mentions = extract_medication_mentions(transcript)

    assert [mention.name for mention in match_exact("Paracetamol", mentions)] == ["Paracetamol"]
    assert [mention.name for mention in match_exact("Ibuprofen", mentions)] == ["Ibuprofen"]


@pytest.mark.parametrize("speaker", ["doctor", "patient"])
def test_mentions_from_each_transcript_speaker_are_reported(speaker):
    transcript = _transcript((speaker, "I mentioned Paracetamol."))

    finding = validate_medication_entity("Paracetamol", transcript)

    assert finding.status == "supported"
    assert finding.matching_mention.speakers == [speaker]


def test_brand_and_generic_names_are_not_treated_as_equivalent():
    transcript = _transcript(("patient", "I took Tylenol yesterday."))

    finding = validate_medication_entity("Acetaminophen", transcript)

    assert finding.status == "unsupported"
    assert finding.matching_mention is None


def test_fuzzy_candidates_do_not_replace_extracted_medication():
    transcript = _transcript(("doctor", "Take Ibuprofen 400 mg."))
    medication = Medication(medicine_name={"value": "Ibuprofn"})
    prescription = Prescription(medications=[medication])
    original = prescription.model_dump()

    finding = validate_medication_entity("Ibuprofn", transcript)

    assert finding.status == "ambiguous"
    assert prescription.model_dump() == original
    assert medication.medicine_name.value == "Ibuprofn"


def test_exact_match_takes_precedence_over_similar_unrelated_candidates():
    transcript = _transcript(("doctor", "Take Paracetamol, not Paracetamolx."))

    finding = validate_medication_entity("Paracetamol", transcript)

    assert finding.status == "supported"
    assert finding.matching_mention.name == "Paracetamol"


def test_c1_preserves_ambiguous_typo_and_marks_for_review_without_mutating_raw():
    quote = "Take Ibuprofen 400 mg."
    transcript = _transcript(("doctor", quote))
    medication = Medication(
        medicine_name={
            "value": "Ibuprofn",
            "evidence": ["u01"],
            "quote": quote,
            "flag": None,
        }
    )
    raw = Prescription(medications=[medication])

    result = draft_c1(transcript, FakeLLM([raw.model_dump_json()]), "{{TRANSCRIPT}}")
    field = result.prescription.medications[0].medicine_name
    raw_field = result.raw_prescription.medications[0].medicine_name
    finding = next(
        entry
        for entry in result.validation_report
        if entry["stage"] == "medication_entity"
        and entry["field"] == "medications[0].medicine_name"
    )

    assert raw_field.value == "Ibuprofn"
    assert field.value == "Ibuprofn"
    assert field.flag == "needs_doctor_check"
    assert finding["status"] == "ambiguous"
    assert finding["candidates"][0]["name"] == "Ibuprofen"


def test_c1_reports_and_clears_unsupported_name_only_in_final_copy():
    quote = "No medicine mentioned today."
    transcript = _transcript(("doctor", quote))
    raw = Prescription(
        medications=[
            Medication(
                medicine_name={
                    "value": "Amoxicillin",
                    "evidence": ["u01"],
                    "quote": quote,
                    "flag": None,
                }
            )
        ]
    )

    result = draft_c1(transcript, FakeLLM([raw.model_dump_json()]), "{{TRANSCRIPT}}")
    finding = next(
        entry
        for entry in result.validation_report
        if entry["stage"] == "medication_entity"
        and entry["field"] == "medications[0].medicine_name"
    )

    assert result.raw_prescription.medications[0].medicine_name.value == "Amoxicillin"
    assert result.prescription.medications[0].medicine_name.value is None
    assert result.prescription.medications[0].medicine_name.flag == "needs_doctor_check"
    assert finding["status"] == "unsupported"
    assert finding["evidence"] == []


def test_c0_pipeline_does_not_run_or_report_c1_entity_matching():
    quote = "Take Paracetamol 500 mg."
    transcript = _transcript(("doctor", quote))
    raw = Prescription(
        medications=[
            Medication(
                medicine_name={
                    "value": "Paracetamol",
                    "evidence": ["u01"],
                    "quote": quote,
                    "flag": None,
                }
            )
        ]
    )

    result = draft_c0(transcript, FakeLLM([raw.model_dump_json()]), "{{TRANSCRIPT}}")

    assert result.prescription.medications[0].medicine_name.value == "Paracetamol"
    assert result.summary()["pipeline"] == "c0"
    assert "validation_report" not in result.summary()
