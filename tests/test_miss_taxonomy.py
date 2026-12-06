"""Tests for eval/miss_taxonomy.py and eval/checker_v3.py. No model is called."""

from __future__ import annotations

import json

import pytest

from eval.cases import Case
from eval.checker_v3 import attr_matches_v3, med_exact_v3, med_view, name_match, v3_text
from eval.miss_taxonomy import (
    analyse_case,
    analyse_run,
    build_counts,
    drop_component,
    said_in,
)
from medscribe.schemas import Prescription, Transcript

LINES = [
    {
        "id": "u01",
        "speaker": "doctor",
        "text": "Take paracetamol 500 mg, one tablet twice a day for five days.",
    },
    {"id": "u02", "speaker": "patient", "text": "Okay, I will take it every morning."},
    {
        "id": "u03",
        "speaker": "doctor",
        "text": "Apply the cream on the affected area. Take it after food.",
    },
]
ATTRS = ("medicine_name", "strength", "dose", "frequency", "duration", "route", "instructions")


def _field(value, ev=("u01",)):
    if value is None:
        return {"value": None, "evidence": [], "flag": "missing"}
    return {"value": value, "evidence": list(ev), "flag": None}


def _rx(**med):
    base = {"medicine_name": "Paracetamol", "strength": "500 mg", "dose": "1 tablet",
            "frequency": "Twice a day", "duration": "5 days"}  # fmt: skip
    base.update(med)
    return {"medications": [{a: _field(base.get(a)) for a in ATTRS}]}


def _case(**gold_med) -> Case:
    return Case(
        case_id="t-001",
        split="dev",
        tags=[],
        transcript=Transcript.model_validate(LINES),
        expected=Prescription.model_validate(_rx(**gold_med)),
    )


def _rec(raw: dict, final: dict | None = None, drops=None, repair=None) -> dict:
    rec = {
        "case_id": "t-001",
        "raw_prescription": Prescription.model_validate(raw).model_dump(),
        "prescription": Prescription.model_validate(final or raw).model_dump(),
        "drops": drops or [],
    }
    if repair:
        rec["repair"] = {"records": repair}
    return rec


def _rows(case, rec, review=None, attr=None):
    rows, _ = analyse_case("r", "c1", rec, case, review or {})
    return [r for r in rows if attr is None or r["attribute"] == attr]


def _only(rows):
    assert len(rows) == 1, rows
    return rows[0]


def test_exact_match_has_no_miss():
    assert _rows(_case(), _rec(_rx())) == []


def test_not_in_transcript_when_gold_value_is_never_said():
    case = _case(route="Oral")  # nobody says "oral"
    r = _only(_rows(case, _rec(_rx()), attr="route"))
    assert r["category"] == "not_in_transcript"


def test_said_model_missed_when_model_left_it_empty():
    r = _only(_rows(_case(), _rec(_rx(duration=None)), attr="duration"))
    assert r["category"] == "said_model_missed"


def test_said_model_wrong_when_model_gave_another_value():
    r = _only(_rows(_case(), _rec(_rx(duration="3 days")), attr="duration"))
    assert r["category"] == "said_model_wrong"


def test_dropped_by_validator_names_the_component():
    reason = "value contains a number absent from its quote"
    drops = [{"path": "medications[0].dose", "reason": reason,
              "original_value": "1 tablet", "original_evidence": ["u01"]}]  # fmt: skip
    r = _only(_rows(_case(), _rec(_rx(), _rx(dose=None), drops), attr="dose"))
    assert (r["category"], r["component"]) == ("dropped_by_validator", "grounding")


def test_dropped_by_postcheck_when_speaker_rule_removed_it():
    drops = [{"path": "medications[0].dose", "reason": "cites non-doctor lines ['u02']",
              "original_value": "1 tablet", "original_evidence": ["u02"]}]  # fmt: skip
    r = _only(_rows(_case(), _rec(_rx(), _rx(dose=None), drops), attr="dose"))
    assert (r["category"], r["component"]) == ("dropped_by_postcheck", "speaker_rule")


def test_dropped_value_not_said_is_blamed_on_the_gold():
    case = _case(route="Oral")
    drops = [{"path": "medications[0].route", "reason": "route value is not explicitly supported",
              "original_value": "Oral", "original_evidence": ["u01"]}]  # fmt: skip
    r = _only(_rows(case, _rec(_rx(route="Oral"), _rx(), drops), attr="route"))
    assert r["category"] == "not_in_transcript"


def test_matcher_too_strict_for_other_words_in_the_same_slot():
    case = _case(frequency="Twice a day")
    r = _only(_rows(case, _rec(_rx(frequency="Twice a day after food")), attr="frequency"))
    assert r["category"] == "matcher_too_strict"


def test_matcher_too_strict_when_the_fact_sits_in_another_slot():
    case = _case(frequency="Twice a day after food")
    rec = _rec(_rx(frequency="Twice a day", instructions="After food"))
    r = _only(_rows(case, rec, attr="frequency"))
    assert (r["category"], r["sub"]) == ("matcher_too_strict", "slot_boundary")


def test_gold_empty_model_filled():
    rec = _rec(_rx(route="Topical"))
    r = _only(_rows(_case(), rec, attr="route"))
    assert r["category"] == "gold_empty_model_filled"


def test_changed_by_repair_when_repair_wrote_the_wrong_value():
    repair = [{"path": "medications[0].route", "status": "applied", "value": "Topical"}]
    r = _only(_rows(_case(), _rec(_rx(route="Topical"), repair=repair), attr="route"))
    assert r["category"] == "changed_by_repair"


def test_needs_review_when_gold_unsaid_but_model_value_is_said():
    case = _case(duration="a week")  # not said; the model's value below is
    r = _only(_rows(case, _rec(_rx(duration="5 days")), attr="duration"))
    assert r["category"] == "needs_review"


def test_review_file_overrides_only_the_listed_code_category():
    case = _case(duration="a week")
    key = "t-001|paracetamol|duration"
    review = {key: {"from": ["needs_review"], "category": "gold_questionable", "note": "n"}}
    r = _only(_rows(case, _rec(_rx(duration="5 days")), review, attr="duration"))
    assert (r["category"], r["review_note"]) == ("gold_questionable", "n")
    other = {key: {"from": ["said_model_wrong"], "category": "gold_questionable"}}
    r = _only(_rows(case, _rec(_rx(duration="5 days")), other, attr="duration"))
    assert r["category"] == "needs_review"


def test_other_when_final_differs_from_raw_with_no_record():
    r = _only(_rows(_case(), _rec(_rx(), _rx(dose=None)), attr="dose"))
    assert r["category"] == "other"


def test_missing_medicine_is_said_model_missed():
    rec = _rec({"medications": []})
    r = _only(_rows(_case(), rec))
    assert (r["attribute"], r["category"]) == ("medicine_name", "said_model_missed")


def test_drop_component_mapping():
    assert drop_component("no evidence cited") == "post_check"
    assert drop_component("cites non-doctor lines ['u02']") == "speaker_rule"
    assert drop_component("quote is not an exact excerpt from the transcript") == "grounding"
    assert (
        drop_component("numeric quantity does not belong to the dose field") == "numeric_validator"
    )
    assert drop_component("route value is not explicitly supported by x") == "field_validator"


def test_said_in_uses_gold_lines_when_given():
    tr = Transcript.model_validate(LINES)
    assert said_in("dose", "1 tablet", tr) is True
    assert said_in("dose", "1 tablet", tr, ["u03"]) is False  # u03 has no count


def test_run_recompute_matches_the_summary(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    (run / "summary.json").write_text(json.dumps({"pipeline": "c0", "med_exact_recall": 0.0}))
    (run / "cases.jsonl").write_text(json.dumps({**_rec(_rx(duration="3 days"))}) + "\n")
    res = analyse_run(run, {"t-001": _case()}, {}, tmp_path)
    assert res["my_med_exact_recall"] == 0.0
    counts = build_counts([res])
    assert counts["check"][0]["agree"] is True
    assert counts["by_run"]["run"]["said_model_wrong"] == 1


# ---- checker v3 rules: what it loosens and what stays strict


def _view(**kw):
    base = {a: None for a in ATTRS} | {"medicine_name": "Paracetamol"}
    return base | kw


@pytest.mark.parametrize(
    ("gold", "pred"),
    [
        ("Paracetamol syrup", "Paracetamol"),
        ("Dextromethorphan", "Dextromethorphan cough syrup"),
    ],
)
def test_v3_name_ignores_dosage_form_words(gold, pred):
    assert name_match(gold, pred)


def test_v3_name_keeps_different_drugs_apart():
    assert not name_match("Cetirizine", "Levocetirizine")
    assert not name_match("Paracetamol", "Pantoprazole")


def test_v3_hindi_numbers_and_days():
    assert v3_text("paanch din") == "5 day"
    assert attr_matches_v3("duration", _view(duration="5 days"), _view(duration="paanch din"))
    assert attr_matches_v3("dose", _view(dose="1 tablet"), _view(dose="ek tablet"))
    assert "do not" in v3_text("do not take")  # English "do" is not the number 2


def test_v3_numbers_stay_strict():
    assert not attr_matches_v3("duration", _view(duration="5 days"), _view(duration="3 days"))
    assert not attr_matches_v3("dose", _view(dose="1 tablet"), _view(dose="2 tablet"))
    assert not attr_matches_v3("dose", _view(dose="1 tablet"), _view(dose="1/2 tablet"))
    assert not attr_matches_v3("strength", _view(strength="500 mg"), _view(strength="250 mg"))


def test_v3_frequency_count_stays_strict():
    assert not attr_matches_v3(
        "frequency", _view(frequency="Twice a day"), _view(frequency="Three times a day")
    )
    assert attr_matches_v3("frequency", _view(frequency="Twice a day"), _view(frequency="BD"))
    assert not attr_matches_v3(
        "frequency", _view(frequency="Twice a day"), _view(frequency="At night")
    )


def test_v3_period_words_stay_strict():
    assert not attr_matches_v3(
        "frequency", _view(frequency="Once a day"), _view(frequency="Once a week")
    )


def test_v3_negation_stays_strict():
    gold = _view(frequency="Twice a day", instructions="Do not take with milk")
    pred = _view(frequency="Twice a day", instructions="Take with milk")
    assert not attr_matches_v3("instructions", gold, pred)


def test_v3_empty_against_filled_fails_unless_the_fact_is_in_another_slot():
    assert not attr_matches_v3("duration", _view(duration=None), _view(duration="5 days"))
    gold = _view(frequency="Twice a day after food")
    pred = _view(frequency="Twice a day", instructions="After food")
    assert attr_matches_v3("frequency", gold, pred)
    assert attr_matches_v3("instructions", gold, pred)


def test_v3_slot_boundary_does_not_hide_a_wrong_count():
    gold = _view(frequency="Twice a day after food")
    pred = _view(frequency="Three times a day", instructions="After food")
    assert not attr_matches_v3("frequency", gold, pred)


def test_med_exact_v3_counts_a_medicine_once():
    expected = Prescription.model_validate(_rx())
    final = Prescription.model_validate(_rx(frequency="Twice a day after food"))
    assert med_exact_v3(expected, final) == (1, 1)
    final = Prescription.model_validate(_rx(duration="3 days"))
    assert med_exact_v3(expected, final) == (0, 1)
    assert med_exact_v3(expected, None) == (0, 1)
    assert med_view(expected.medications[0])["medicine_name"] == "Paracetamol"


def test_v3_accepts_everything_v2_accepts():
    # v2 reads "once daily at night" and "at night" as the same frequency code
    gold = _view(frequency="At night")
    pred = _view(frequency="Once daily at night")
    assert attr_matches_v3("frequency", gold, pred)
