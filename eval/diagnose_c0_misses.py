"""Compare a saved C0 run with the dev goldens and print missed/extra fields."""

import argparse
import json
from pathlib import Path

from eval.cases import load_cases
from eval.checkers import items, values_match
from medscribe.schemas import Prescription


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", required=True)
    args = parser.parse_args()

    root = Path.cwd()
    result_file = root / args.run_dir / "cases.jsonl"
    records = {row["case_id"]: row for row in map(json.loads, result_file.read_text().splitlines())}

    for case in load_cases(root / "eval/golden", "dev"):
        record = records[case.case_id]
        predicted = Prescription.model_validate(record["prescription"])
        unmatched_predictions = list(items(predicted))
        missed = []

        for expected in items(case.expected):
            matched = False
            for index, prediction in enumerate(unmatched_predictions):
                if prediction.key == expected.key and values_match(
                    prediction.value, expected.value, expected.fuzzy
                ):
                    del unmatched_predictions[index]
                    matched = True
                    break

            if not matched:
                missed.append(
                    {
                        "field": expected.key,
                        "expected": expected.value,
                        "predicted_candidates": [
                            item.value for item in unmatched_predictions if item.key == expected.key
                        ],
                    }
                )

        if missed or unmatched_predictions:
            print(f"\n{'=' * 60}")
            print(f"CASE: {case.case_id}")

            for item in missed:
                print("\nMISSED:")
                print(json.dumps(item, indent=2, default=str))

            for item in unmatched_predictions:
                print("\nUNMATCHED PREDICTION:")
                print(f"{item.key} = {item.value}")


if __name__ == "__main__":
    main()
