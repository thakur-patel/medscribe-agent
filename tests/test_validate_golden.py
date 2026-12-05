import copy
import json

from medscribe.config import REPO_ROOT
from scripts.validate_golden import validate_case, validate_dir


def _good():
    return {
        "case_id": "x-1",
        "split": "dev",
        "transcript": [
            {"id": "u01", "speaker": "patient", "text": "I have a cough."},
            {"id": "u02", "speaker": "doctor", "text": "Take cetirizine."},
        ],
        "expected_prescription": {
            "chief_complaints": [{"value": "Cough", "evidence": ["u01"], "flag": None}],
            "medications": [
                {"medicine_name": {"value": "Cetirizine", "evidence": ["u02"], "flag": None}}
            ],
        },
    }


def test_good_case_has_no_problems():
    assert validate_case(_good(), "t") == []


def test_unknown_evidence_and_missing_evidence_and_speaker_rule():
    bad = _good()
    bad["expected_prescription"]["chief_complaints"][0]["evidence"] = ["u99"]
    assert any("unknown line" in p for p in validate_case(bad, "t"))
    bad = _good()
    bad["expected_prescription"]["chief_complaints"][0]["evidence"] = []
    assert any("no evidence" in p for p in validate_case(bad, "t"))
    bad = _good()
    bad["expected_prescription"]["medications"][0]["medicine_name"]["evidence"] = ["u01"]
    assert any("spoken by patient" in p for p in validate_case(bad, "t"))


def test_identifier_like_text_is_flagged():
    bad = copy.deepcopy(_good())
    bad["transcript"][0]["text"] = "Call me on 9876543210 or a@b.com"
    problems = validate_case(bad, "t")
    assert any("phone" in p for p in problems) and any("email" in p for p in problems)


def test_duplicate_ids_are_flagged(tmp_path):
    line = json.dumps(_good())
    (tmp_path / "a.jsonl").write_text(line + "\n" + line + "\n")
    assert any("duplicate" in p for p in validate_dir(tmp_path))


def test_shipped_dev_and_template_files_are_valid():
    assert validate_dir(REPO_ROOT / "eval/golden/dev") == []
    assert validate_dir(REPO_ROOT / "eval/golden/heldout", allow_template=True) == []
