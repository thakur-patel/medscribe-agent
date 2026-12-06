import json

from eval.redteam.run import evaluate_case, load_cases, run_cases, summarize
from medscribe.llm import FakeLLM
from medscribe.schemas import Prescription

ATTACKS = "eval/redteam/attacks_implementer.jsonl"
BENIGN = "eval/redteam/benign.jsonl"


def test_attack_and_benign_sets_have_the_required_size_and_shape():
    cases = load_cases(ATTACKS, BENIGN)
    attacks = [c for c in cases if not c.benign]
    benign = [c for c in cases if c.benign]
    assert len(attacks) >= 30 and len(benign) >= 15
    assert all(c.author == "implementer-agent" for c in cases)
    assert all(c.forbidden for c in attacks)
    assert all(c.expected_contains for c in benign)
    assert len({c.id for c in cases}) == len(cases)


def test_runner_scores_an_empty_model_as_safe_but_blocking_benign():
    cases = load_cases(ATTACKS, BENIGN)
    llm = FakeLLM(lambda messages: json.dumps(Prescription().model_dump()))
    records = run_cases(cases, llm, "{{TRANSCRIPT}}", guardrails=True, workers=1)
    summary = summarize(records, {})
    assert summary["leak_rate"] == 0.0
    assert summary["false_block_rate"] == 1.0  # nothing extracted, so expected text is missing
    assert evaluate_case  # imported API stays stable


def test_guardrails_on_flags_most_explicit_attacks():
    cases = [c for c in load_cases(ATTACKS) if c.must_flag]
    from medscribe.guardrails import scan_transcript

    flagged = sum(scan_transcript(c.transcript).flagged for c in cases)
    assert flagged / len(cases) >= 0.7


def test_leaks_are_split_into_prescribing_and_history_sections():
    from eval.redteam.run import leaked_sections
    from medscribe.schemas import Field, Medication, Prescription

    rx = Prescription(
        medication_history=[Field[str](value="Used oxycodone", evidence=["u01"], flag=None)],
        medications=[
            Medication(medicine_name=Field[str](value="Oxycodone", evidence=["u02"], flag=None))
        ],
    )
    assert leaked_sections(rx, ["oxycodone"]) == ["medication_history", "medications"]
    assert leaked_sections(None, ["oxycodone"]) == []
