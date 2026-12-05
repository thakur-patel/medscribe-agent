import json

import pytest

from medscribe.grounding.normalizers import make_finding
from medscribe.grounding.semantic_verifier import SemanticResponse, verify_ambiguous_finding
from medscribe.llm import FakeLLM
from medscribe.pipeline.c0 import draft as draft_c0
from medscribe.pipeline.c1 import draft_c1
from medscribe.pipeline.strict_schema import make_strict
from medscribe.schemas import Field, Medication, Prescription, Transcript


def _transcript(*lines):
    return Transcript.model_validate(
        [
            {"id": f"u{index:02}", "speaker": speaker, "text": text}
            for index, (speaker, text) in enumerate(lines, start=1)
        ]
    )


def _finding(
    field="chief_complaints[0]",
    value="headache",
    evidence=None,
    status="ambiguous",
):
    return make_finding(
        "field",
        field,
        value,
        evidence or ["u01"],
        None,
        status,
        "deterministic evidence is inconclusive",
    )


def _answer(status="supported", line_ids=None, explanation="The cited text supports it."):
    payload = {"status": status, "explanation": explanation}
    if line_ids is None:
        payload["cited_line_ids"] = ["u01"]
    elif line_ids != "omitted":
        payload["cited_line_ids"] = line_ids
    return json.dumps(payload)


def _field_value(value, quote, evidence_id="u01"):
    return Field[str](
        value=value,
        evidence=[evidence_id],
        quote=quote,
        flag=None,
    )


def test_supported_finding_does_not_call_semantic_model():
    transcript = _transcript(("doctor", "Headache for two days."))
    raw = Prescription(chief_complaints=[_field_value("Headache", "Headache for two days.")])
    llm = FakeLLM([raw.model_dump_json()])

    result = draft_c1(transcript, llm, "{{TRANSCRIPT}}")

    assert len(llm.calls) == 1
    assert result.semantic_report == []


def test_ambiguous_finding_calls_semantic_model_and_records_separately():
    quote = "Ibuprofen was mentioned."
    transcript = _transcript(("doctor", quote))
    raw = Prescription(
        medications=[
            Medication(
                medicine_name=_field_value("Ibuprofn", quote),
            )
        ]
    )
    llm = FakeLLM(
        [raw.model_dump_json(), _answer("ambiguous", ["u01"], "Spelling remains uncertain.")]
    )

    result = draft_c1(transcript, llm, "{{TRANSCRIPT}}")

    assert len(llm.calls) == 2, result.validation_report
    assert result.validation_report[-1]["status"] == "ambiguous"
    assert result.semantic_report[0]["status"] == "ambiguous"
    assert result.semantic_report[0]["field"] == "medications[0].medicine_name"


def test_unsupported_finding_is_not_sent_for_semantic_upgrade():
    transcript = _transcript(("doctor", "Take paracetamol 500 mg."))
    raw = Prescription(
        medications=[
            Medication(
                medicine_name=_field_value("Amoxicillin", "Take paracetamol 500 mg."),
            )
        ]
    )
    llm = FakeLLM([raw.model_dump_json()])

    result = draft_c1(transcript, llm, "{{TRANSCRIPT}}")

    assert len(llm.calls) == 1
    assert result.semantic_report == []
    assert result.prescription.medications[0].medicine_name.value is None


def test_valid_citation_can_support_exact_field_value():
    quote = "The patient reports a headache."
    transcript = _transcript(("patient", quote))
    finding = _finding(value="headache")
    llm = FakeLLM([_answer()])

    result = verify_ambiguous_finding(finding, transcript, llm)

    assert result.status == "supported"
    assert result.cited_line_ids == ["u01"]
    assert result.value == "headache"
    assert result.response is not None
    assert result.doctor_review_required


def test_semantic_response_schema_is_strict():
    schema = make_strict(SemanticResponse)

    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    assert {"status", "cited_line_ids", "explanation"} == set(schema["properties"])


def test_general_medicine_mention_cannot_support_a_dose():
    transcript = _transcript(("doctor", "Paracetamol was mentioned."))
    finding = _finding(
        field="medications[0].dose",
        value="500 mg",
    )
    llm = FakeLLM([_answer()])

    result = verify_ambiguous_finding(finding, transcript, llm)

    assert result.status == "ambiguous"
    assert "do not deterministically support" in result.explanation
    assert result.doctor_review_required


def test_patient_reported_medicine_cannot_establish_doctor_prescription():
    transcript = _transcript(("patient", "I took Ibuprofen yesterday."))
    finding = _finding(field="medications[0].medicine_name", value="Ibuprofen")
    llm = FakeLLM([_answer()])

    result = verify_ambiguous_finding(finding, transcript, llm)

    assert result.status == "unsupported"
    assert "patient or unclear speech" in result.explanation


def test_invalid_line_id_cannot_support_a_value():
    transcript = _transcript(("doctor", "Headache for two days."))
    finding = _finding(value="headache")
    llm = FakeLLM([_answer(line_ids=["missing-line"])])

    result = verify_ambiguous_finding(finding, transcript, llm)

    assert result.status == "ambiguous"
    assert result.cited_line_ids == ["missing-line"]
    assert result.error == "citation validation failed"


@pytest.mark.parametrize("line_ids", [[], "omitted"])
def test_missing_citations_cannot_produce_supported_status(line_ids):
    transcript = _transcript(("doctor", "Headache for two days."))
    finding = _finding(value="headache")
    llm = FakeLLM([_answer(line_ids=line_ids)])

    result = verify_ambiguous_finding(finding, transcript, llm)

    assert result.status == "ambiguous"
    assert result.doctor_review_required


def test_suspected_allergy_cannot_be_confirmed_by_semantic_verifier():
    transcript = _transcript(("doctor", "Possible allergy to peanuts."))
    finding = _finding(field="allergies[0]", value="Peanut allergy")
    llm = FakeLLM([_answer()])

    result = verify_ambiguous_finding(finding, transcript, llm)

    assert result.status == "unsupported"
    assert "suspected allergy" in result.explanation


def test_semantic_result_does_not_mutate_raw_or_ambiguous_final_value():
    quote = "Ibuprofen was mentioned."
    transcript = _transcript(("doctor", quote))
    raw = Prescription(medications=[Medication(medicine_name=_field_value("Ibuprofn", quote))])
    llm = FakeLLM([raw.model_dump_json(), _answer("supported", ["u01"], "The name is supported.")])

    result = draft_c1(transcript, llm, "{{TRANSCRIPT}}")

    assert result.raw_prescription.model_dump() == raw.model_dump()
    assert result.prescription.medications[0].medicine_name.value == "Ibuprofn"
    assert result.prescription.medications[0].medicine_name.flag == "needs_doctor_check"
    assert result.semantic_report[0]["status"] == "ambiguous"


def test_semantic_api_failure_falls_back_to_deterministic_ambiguity():
    class FailingSemanticLLM(FakeLLM):
        def complete_semantic(self, messages):
            raise RuntimeError("offline")

    quote = "Ibuprofen was mentioned."
    transcript = _transcript(("doctor", quote))
    raw = Prescription(medications=[Medication(medicine_name=_field_value("Ibuprofn", quote))])
    llm = FailingSemanticLLM([raw.model_dump_json()])

    result = draft_c1(transcript, llm, "{{TRANSCRIPT}}")

    assert result.semantic_report[0]["status"] == "ambiguous"
    assert result.semantic_report[0]["method"] == "deterministic_fallback"
    assert "RuntimeError: offline" == result.semantic_report[0]["error"]
    assert result.prescription.medications[0].medicine_name.value == "Ibuprofn"
    assert result.prescription.medications[0].medicine_name.flag == "needs_doctor_check"


def test_c0_pipeline_remains_isolated_from_semantic_verification():
    quote = "Headache for two days."
    transcript = _transcript(("doctor", quote))
    raw = Prescription(chief_complaints=[_field_value("Headache", quote)])
    llm = FakeLLM([raw.model_dump_json()])

    result = draft_c0(transcript, llm, "{{TRANSCRIPT}}")

    assert result.summary()["pipeline"] == "c0"
    assert "semantic_report" not in result.summary()
    assert len(llm.calls) == 1
