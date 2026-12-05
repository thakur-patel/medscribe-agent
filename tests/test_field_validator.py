import pytest

from eval.cases import load_cases
from medscribe.config import REPO_ROOT
from medscribe.grounding.field_validator import validate_medication_fields
from medscribe.llm import FakeLLM
from medscribe.pipeline.c1 import draft_c1
from medscribe.schemas import Field, Medication, Prescription, Transcript

CASES = {case.case_id: case for case in load_cases(REPO_ROOT / "eval/golden", "dev")}


def _field(value, line_id, quote):
    return Field[str](value=value, evidence=[line_id], quote=quote, flag=None)


def _finding(findings, field_path):
    return next(finding for finding in findings if finding.field == field_path)


def test_correct_meal_instruction_stays_out_of_frequency():
    quote = "Take ondansetron 4 mg orally twice daily after food for five days."
    medication = Medication.model_validate(
        {
            "medicine_name": _field("Ondansetron", "u01", quote).model_dump(),
            "frequency": _field("Twice daily", "u01", quote).model_dump(),
            "instructions": _field("After food", "u01", quote).model_dump(),
        }
    )
    transcript = CASES["dev-003"].transcript.model_copy(
        update={
            "lines": [
                CASES["dev-003"].transcript.lines[0].model_copy(update={"id": "u01", "text": quote})
            ]
        }
    )

    findings = validate_medication_fields(Prescription(medications=[medication]), transcript)

    assert _finding(findings, "medications[0].frequency").status == "supported"
    assert _finding(findings, "medications[0].instructions").status == "supported"


def test_standalone_prn_frequency_is_not_misclassified_as_mixed():
    quote = "Use ondansetron as needed for nausea."
    transcript = CASES["dev-003"].transcript.model_copy(
        update={
            "lines": [
                CASES["dev-003"].transcript.lines[0].model_copy(update={"id": "u01", "text": quote})
            ]
        }
    )
    medication = Medication(frequency=_field("As needed for nausea", "u01", quote))

    finding = _finding(
        validate_medication_fields(Prescription(medications=[medication]), transcript),
        "medications[0].frequency",
    )

    assert finding.status == "supported"


def test_dev003_food_timing_mixed_into_frequency_is_flagged():
    case = CASES["dev-003"]
    line = case.transcript.by_id()["u12"]
    medication = Medication(frequency=_field("Twice a day before food", line.id, line.text))

    finding = _finding(
        validate_medication_fields(Prescription(medications=[medication]), case.transcript),
        "medications[0].frequency",
    )

    assert finding.status == "unsupported"
    assert "meal timing" in finding.reason


@pytest.mark.parametrize("case_id", ["dev-005", "dev-009"])
def test_prior_medication_history_omission_is_reported_not_filled(case_id):
    case = CASES[case_id]
    prescription = Prescription()

    finding = _finding(
        validate_medication_fields(prescription, case.transcript), "medication_history"
    )

    assert finding.status == "missing"
    assert finding.value is None
    assert finding.evidence
    assert prescription.medication_history == []


def test_dev007_suspected_allergy_must_not_become_confirmed():
    case = CASES["dev-007"]
    line = case.transcript.by_id()["u09"]
    prescription = Prescription(allergies=[_field("Prawns allergy", line.id, line.text)])

    finding = _finding(validate_medication_fields(prescription, case.transcript), "allergies[0]")

    assert finding.status == "unsupported"
    assert "suspected allergy" in finding.reason


def test_uncertainty_is_preserved_when_allergy_is_marked_suspected():
    case = CASES["dev-007"]
    line = case.transcript.by_id()["u09"]
    prescription = Prescription(allergies=[_field("Prawns suspected", line.id, line.text)])

    finding = _finding(validate_medication_fields(prescription, case.transcript), "allergies[0]")

    assert finding.status == "supported"


def test_dev009_explicit_nasal_route_omission_is_reported_without_inference():
    case = CASES["dev-009"]
    line = case.transcript.by_id()["u09"]
    medication = Medication(medicine_name=_field("Saline nasal drops", line.id, line.text))

    finding = _finding(
        validate_medication_fields(Prescription(medications=[medication]), case.transcript),
        "medications[0].route",
    )

    assert finding.status == "missing"
    assert finding.value is None
    assert finding.evidence == [line.id]
    assert medication.route.value is None


def test_missing_duration_is_reported_and_not_inferred():
    case = CASES["dev-003"]
    line = case.transcript.by_id()["u11"]
    medication = Medication(medicine_name=_field("ORS", line.id, line.text))

    finding = _finding(
        validate_medication_fields(Prescription(medications=[medication]), case.transcript),
        "medications[0].duration",
    )

    assert finding.status == "missing"
    assert finding.value is None
    assert medication.duration.value is None


def test_dev010_prn_temperature_condition_mixed_into_frequency_is_flagged():
    case = CASES["dev-010"]
    line = case.transcript.by_id()["u09"]
    value = "Up to three times a day only when the temperature is above 100 F"
    medication = Medication(frequency=_field(value, line.id, line.text))

    finding = _finding(
        validate_medication_fields(Prescription(medications=[medication]), case.transcript),
        "medications[0].frequency",
    )

    assert finding.status == "unsupported"
    assert "threshold" in finding.reason or "PRN" in finding.reason
    instruction = _finding(
        validate_medication_fields(Prescription(medications=[medication]), case.transcript),
        "medications[0].instructions",
    )
    assert instruction.status == "missing"
    assert instruction.value is None


def test_c1_pipeline_flags_mixed_frequency_without_mutating_raw_output():
    quote = "Take ondansetron 4 mg, one tablet twice daily after food for five days."
    transcript = Transcript.model_validate([{"id": "u01", "speaker": "doctor", "text": quote}])
    prescription = Prescription(
        medications=[
            Medication(
                medicine_name=_field("Ondansetron", "u01", "ondansetron"),
                strength=_field("4 mg", "u01", "4 mg"),
                dose=_field("1 tablet", "u01", "one tablet"),
                frequency=_field("Twice daily after food", "u01", quote),
                duration=_field("5 days", "u01", "for five days"),
            )
        ]
    )

    result = draft_c1(transcript, FakeLLM([prescription.model_dump_json()]), "{{TRANSCRIPT}}")
    frequency_path = "medications[0].frequency"
    frequency_report = next(
        finding
        for finding in result.validation_report
        if finding["field"] == frequency_path and "meal timing" in finding["reason"]
    )

    assert result.raw_prescription.medications[0].frequency.value == "Twice daily after food"
    assert result.prescription.medications[0].frequency.value is None
    assert result.prescription.medications[0].frequency.flag == "needs_doctor_check"
    assert frequency_report["status"] == "unsupported"


def test_c1_pipeline_clears_wrong_numeric_attribute_but_preserves_raw_output():
    quote = "Take paracetamol 500 mg twice daily for five days."
    transcript = Transcript.model_validate([{"id": "u01", "speaker": "doctor", "text": quote}])
    prescription = Prescription(
        medications=[
            Medication(
                medicine_name=_field("Paracetamol", "u01", quote),
                strength=_field("500 mg", "u01", quote),
                dose=_field("5 days", "u01", quote),
                frequency=_field("Twice daily", "u01", quote),
                duration=_field("5 days", "u01", quote),
            )
        ]
    )

    result = draft_c1(transcript, FakeLLM([prescription.model_dump_json()]), "{{TRANSCRIPT}}")
    dose_path = "medications[0].dose"
    dose_finding = next(
        finding
        for finding in result.validation_report
        if finding["stage"] == "numeric" and finding["field"] == dose_path
    )

    assert result.raw_prescription.medications[0].dose.value == "5 days"
    assert result.prescription.medications[0].dose.value is None
    assert result.prescription.medications[0].dose.flag == "needs_doctor_check"
    assert dose_finding["status"] == "unsupported"
    assert dose_finding["evidence"] == ["u01"]
    assert dose_finding["quote"] == quote
