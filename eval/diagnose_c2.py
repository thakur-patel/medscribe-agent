"""Generate field, medication, and component-timing diagnostics from saved runs."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from eval.cases import Case, load_cases
from eval.checkers import FUZZY_MED_ATTRS, items, normalize, values_match
from medscribe.config import REPO_ROOT
from medscribe.schemas import MEDICATION_ATTRS, Prescription


def _read_run(path: Path) -> dict[str, dict[str, Any]]:
    records = {}
    for line in (path / "cases.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            records[record["case_id"]] = record
    return records


def _prescription(record: dict[str, Any], key: str) -> Prescription | None:
    payload = record.get(key)
    return Prescription.model_validate(payload) if payload is not None else None


def _field_records(rx: Prescription | None) -> list[dict[str, Any]]:
    if rx is None:
        return []
    return [
        {"key": item.key, "value": item.value, "fuzzy": item.fuzzy, "negative": item.negative}
        for item in items(rx)
    ]


def _matches(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return left["key"] == right["key"] and values_match(
        left["value"], right["value"], left["fuzzy"] or right["fuzzy"]
    )


def _unmatched(
    source: list[dict[str, Any]],
    target: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    remaining = list(target)
    misses = []
    for expected in source:
        for index, observed in enumerate(remaining):
            if _matches(expected, observed):
                del remaining[index]
                break
        else:
            misses.append(expected)
    return misses, remaining


def _match_detail(
    expected: list[dict[str, Any]],
    observed: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    unused = list(observed)
    details = []
    for item in expected:
        match = next((i for i, candidate in enumerate(unused) if _matches(item, candidate)), None)
        details.append(
            {
                **item,
                "matched": match is not None,
                "observed": unused.pop(match) if match is not None else None,
            }
        )
    return details


def _drop_reason(record: dict[str, Any], expected: dict[str, Any]) -> str | None:
    for drop in record.get("drops", []):
        original_value = drop.get("original_value")
        if original_value is not None and normalize(str(original_value)) == expected["value"]:
            return drop.get("reason")
    return None


def _field_diagnostics(
    cases: list[Case],
    runs: dict[str, dict[str, dict[str, Any]]],
) -> dict[str, Any]:
    case_results = []
    aggregate = Counter()
    for case in cases:
        expected_rx = case.expected
        c0_record = runs["C0"][case.case_id]
        c1_record = runs["C1"][case.case_id]
        c2_record = runs["C2"][case.case_id]
        prescriptions = {
            "expected": expected_rx,
            "C0_final": _prescription(c0_record, "prescription"),
            "C1_final": _prescription(c1_record, "prescription"),
            "C2_raw": _prescription(c2_record, "raw_prescription"),
            "C2_final": _prescription(c2_record, "prescription"),
        }
        observations = {name: _field_records(rx) for name, rx in prescriptions.items()}
        expected_items = observations["expected"]
        details = {
            name: _match_detail(expected_items, observed)
            for name, observed in observations.items()
            if name != "expected"
        }
        miss_and_fp = {}
        for name, observed in observations.items():
            if name == "expected":
                continue
            misses, false_positives = _unmatched(expected_items, observed)
            miss_and_fp[name] = {
                "false_negatives": misses,
                "false_positives": false_positives,
            }

        c0_fields = observations["C0_final"]
        c2raw_fields = observations["C2_raw"]
        c2final_fields = observations["C2_final"]
        c0_not_raw, _ = _unmatched(c0_fields, c2raw_fields)
        c0_not_final, _ = _unmatched(c0_fields, c2final_fields)
        c0_to_c2 = []
        for field in c0_not_final:
            raw_present = any(_matches(field, candidate) for candidate in c2raw_fields)
            classification = (
                "removed_by_grounding_or_validation"
                if raw_present
                else "missing_from_C2_extraction"
            )
            c0_to_c2.append(
                {
                    **field,
                    "classification": classification,
                    "c2_drop_reason": _drop_reason(c2_record, field) if raw_present else None,
                }
            )
        expected_regressions = []
        for expected_field in expected_items:
            c0_match = next(
                (
                    entry
                    for entry in details["C0_final"]
                    if entry["key"] == expected_field["key"]
                    and entry["value"] == expected_field["value"]
                ),
                None,
            )
            c2_final_match = next(
                (
                    entry
                    for entry in details["C2_final"]
                    if entry["key"] == expected_field["key"]
                    and entry["value"] == expected_field["value"]
                ),
                None,
            )
            if (
                c0_match
                and c0_match["matched"]
                and (not c2_final_match or not c2_final_match["matched"])
            ):
                c2_raw_match = next(
                    (
                        entry
                        for entry in details["C2_raw"]
                        if entry["key"] == expected_field["key"]
                        and entry["value"] == expected_field["value"]
                    ),
                    None,
                )
                stage = (
                    "grounding_or_validation"
                    if c2_raw_match and c2_raw_match["matched"]
                    else "extraction"
                )
                expected_regressions.append(
                    {
                        "expected_field": expected_field,
                        "stage": stage,
                        "drop_reason": _drop_reason(c2_record, expected_field)
                        if stage == "grounding_or_validation"
                        else None,
                    }
                )

        c2raw_only, _ = _unmatched(c2raw_fields, c0_fields)
        c2final_only, _ = _unmatched(c2final_fields, c0_fields)
        for name, result in miss_and_fp.items():
            aggregate[f"{name}_false_negatives"] += len(result["false_negatives"])
            aggregate[f"{name}_false_positives"] += len(result["false_positives"])
        aggregate["C0_present_C2_final_missing"] += len(c0_to_c2)
        aggregate["C0_correct_expected_fields_lost_in_C2"] += len(expected_regressions)
        aggregate["C0_present_C2_raw_missing"] += len(c0_not_raw)
        aggregate["C2_raw_values_not_in_C0"] += len(c2raw_only)
        aggregate["C2_final_values_not_in_C0"] += len(c2final_only)
        case_results.append(
            {
                "case_id": case.case_id,
                "expected_field_count": len(expected_items),
                "matching_by_pipeline": details,
                "false_negatives_and_positives": miss_and_fp,
                "C0_final_fields_missing_from_C2": c0_to_c2,
                "C0_fields_absent_from_C2_raw": c0_not_raw,
                "expected_fields_matched_by_C0_but_missed_by_C2": expected_regressions,
                "C2_raw_values_not_in_C0": c2raw_only,
                "C2_final_values_not_in_C0": c2final_only,
            }
        )
    return {
        "case_count": len(cases),
        "aggregate_counts": dict(sorted(aggregate.items())),
        "cases": case_results,
    }


def _find_medication(
    rx: Prescription | None,
    expected_name: str,
    index: int,
) -> tuple[Any | None, str]:
    if rx is None:
        return None, "prescription_missing"
    expected_normalized = normalize(expected_name)
    for med in rx.medications:
        if med.medicine_name.value and normalize(med.medicine_name.value) == expected_normalized:
            return med, "matched_by_name"
    if index < len(rx.medications):
        return rx.medications[index], "matched_by_position_name_mismatch"
    return None, "not_found"


def _med_value(medication: Any | None, attribute: str) -> str | None:
    if medication is None:
        return None
    value = getattr(medication, attribute).value
    return normalize(value, attribute) if value is not None else None


def _attribute_matches(expected: str | None, actual: str | None, attribute: str) -> bool:
    if expected is None or actual is None:
        return expected is actual
    return values_match(expected, actual, attribute in FUZZY_MED_ATTRS)


def _medication_diagnostics(
    cases: list[Case],
    runs: dict[str, dict[str, dict[str, Any]]],
) -> dict[str, Any]:
    case_results = []
    aggregate = Counter()
    for case in cases:
        records = {name: runs[name][case.case_id] for name in ("C0", "C1", "C2")}
        c0_rx = _prescription(records["C0"], "prescription")
        c1_rx = _prescription(records["C1"], "prescription")
        c2_raw_rx = _prescription(records["C2"], "raw_prescription")
        c2_final_rx = _prescription(records["C2"], "prescription")
        prescriptions = {
            "C0_final": c0_rx,
            "C1_final": c1_rx,
            "C2_raw": c2_raw_rx,
            "C2_final": c2_final_rx,
        }
        case_medications = []
        for expected_index, expected_med in enumerate(case.expected.medications):
            expected_name = expected_med.medicine_name.value or ""
            values = {}
            for pipeline, rx in prescriptions.items():
                med, match_method = _find_medication(rx, expected_name, expected_index)
                values[pipeline] = {
                    "match_method": match_method,
                    **{
                        attribute: _med_value(med, attribute)
                        for attribute in ("medicine_name", *MEDICATION_ATTRS)
                    },
                }
            expected_values = {
                "medicine_name": normalize(expected_name) if expected_name else None,
                **{
                    attribute: _med_value(expected_med, attribute)
                    for attribute in MEDICATION_ATTRS
                    if attribute != "medicine_name"
                },
            }
            correctness = {}
            for attribute, expected_value in expected_values.items():
                correctness[attribute] = {
                    pipeline: _attribute_matches(
                        expected_value, values[pipeline][attribute], attribute
                    )
                    for pipeline in prescriptions
                }

            c2_candidate_groups = records["C2"].get("medication_candidates", [])
            group = next(
                (
                    candidate_group
                    for candidate_group in c2_candidate_groups
                    if normalize(candidate_group.get("prescribed_name", ""))
                    == normalize(expected_name)
                ),
                None,
            )
            candidate_values = group.get("candidates", []) if group else []
            candidates = [
                {
                    "name": candidate.get("name"),
                    "source_id": candidate.get("source_id"),
                    "match_kind": candidate.get("match_kind"),
                    "exact_match": candidate.get("exact_match"),
                    "sound_alike": candidate.get("sound_alike"),
                    "candidate_only": candidate.get("candidate_only"),
                    "prescription_action": candidate.get("prescription_action"),
                }
                for candidate in candidate_values
            ]
            c2_raw = values["C2_raw"]
            c2_final = values["C2_final"]
            c2_stage_changes = [
                attribute
                for attribute in MEDICATION_ATTRS
                if c2_raw[attribute] != c2_final[attribute]
            ]
            medication_drops = [
                drop
                for drop in records["C2"].get("drops", [])
                if drop.get("path", "").startswith(f"medications[{expected_index}].")
            ]
            exact_match_by_output = {
                pipeline: all(
                    correctness[attribute][pipeline]
                    for attribute in ("medicine_name", "strength", "dose", "frequency", "duration")
                )
                for pipeline in prescriptions
            }
            case_medications.append(
                {
                    "expected_medication_index": expected_index,
                    "expected": expected_values,
                    "outputs": values,
                    "attribute_matches_expected": correctness,
                    "exact_match_by_output": exact_match_by_output,
                    "C2_raw_to_final_changed_attributes": c2_stage_changes,
                    "C2_raw_to_final_drops": medication_drops,
                    "formulary_candidates": candidates,
                    "formulary_did_not_change_prescription": True,
                }
            )
            for pipeline in prescriptions:
                exact_attrs = ("medicine_name", "strength", "dose", "frequency", "duration")
                exact_match = all(correctness[attr][pipeline] for attr in exact_attrs)
                aggregate[f"{pipeline}_exact_medication_matches"] += int(exact_match)
                aggregate[f"{pipeline}_expected_medications"] += 1
            aggregate["C2_medications_with_raw_final_changes"] += bool(c2_stage_changes)
            aggregate["C2_medications_with_candidates"] += bool(candidates)

        case_results.append({"case_id": case.case_id, "medications": case_medications})
    return {
        "case_count": len(cases),
        "aggregate_counts": dict(sorted(aggregate.items())),
        "cases": case_results,
    }


def _performance_diagnostics(
    runs: dict[str, dict[str, dict[str, Any]]],
    c2_summary_path: Path,
) -> dict[str, Any]:
    c2_records = runs["C2"].values()
    c2_summary = json.loads((c2_summary_path / "summary.json").read_text(encoding="utf-8"))
    c1_records = runs["C1"].values()
    return {
        "source": "saved evaluation telemetry only; no live service/database timings were captured",
        "C1_extraction": {
            "total_latency_s": sum(
                record.get("extraction_latency_s", 0.0) for record in c1_records
            ),
            "provider_cost_usd": c1_records
            and _sum_known([record.get("extraction_provider_cost_usd") for record in c1_records]),
        },
        "C2_extraction": {
            "total_latency_s": c2_summary.get("extraction_total_latency_s"),
            "provider_cost_usd": c2_summary.get("extraction_provider_cost_usd"),
        },
        "C2_semantic_verification": {
            "calls": c2_summary.get("semantic_call_count"),
            "total_latency_s": c2_summary.get("semantic_total_latency_s"),
            "provider_cost_usd": c2_summary.get("semantic_total_cost_usd"),
        },
        "C2_embeddings": {
            "index_calls": c2_summary.get("embedding_index_call_count"),
            "index_latency_s": c2_summary.get("embedding_index_latency_s"),
            "index_cost_usd": c2_summary.get("embedding_index_provider_cost_usd"),
            "query_calls": c2_summary.get("embedding_query_call_count"),
            "query_latency_s": c2_summary.get("embedding_query_latency_s"),
            "query_cost_usd": c2_summary.get("embedding_query_provider_cost_usd"),
        },
        "C2_end_to_end_case_runner": {
            "total_case_latency_s": c2_summary.get("combined_end_to_end_latency_s"),
            "median_case_latency_s": c2_summary.get("latency_s_median"),
            "p95_case_latency_s": c2_summary.get("latency_s_p95"),
            "meaning": (
                "C1 extraction/grounding plus direct retrieval/rule evaluation; "
                "not full graph/API workflow"
            ),
        },
        "not_measured": {
            "lexical_retrieval_latency": "not instrumented separately",
            "vector_retrieval_latency": "only embedding-provider request latency is measured",
            "MCP_request_latency": "C2 eval calls in-process components directly, not MCP",
            "rules_execution_latency": "not instrumented separately",
            "prescription_assembly_latency": "assembly is not invoked by C2 eval runner",
            "database_persistence_latency": "persistence is not invoked by C2 eval runner",
            "graph_checkpoint_latency": "graph is not invoked by C2 eval runner",
            "patient_record_latency": "patient lookup is not invoked by C2 eval runner",
            "audio_transcription_latency": "no audio is used in this transcript eval",
        },
        "C2_record_count": len(list(c2_records)),
    }


def _sum_known(values: list[float | None]) -> float | None:
    if any(value is None for value in values):
        return None
    return sum(value for value in values if value is not None)


def _write_reports(output: Path, fields: dict, medications: dict, performance: dict) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / "field_regressions.json").write_text(
        json.dumps(fields, indent=2) + "\n", encoding="utf-8"
    )
    (output / "medication_regressions.json").write_text(
        json.dumps(medications, indent=2) + "\n", encoding="utf-8"
    )
    (output / "performance.json").write_text(
        json.dumps(performance, indent=2) + "\n", encoding="utf-8"
    )
    field_lines = [
        "# C2 field regression diagnostics",
        "",
        f"Cases analyzed: {fields['case_count']}",
        "",
        "## Aggregate mismatch counts",
        "",
        "False negatives are expected items unmatched by the output; false positives are "
        "output items unmatched by the expected case. C2 extraction misses are separated "
        "from values removed by existing grounding or validators.",
        "",
    ]
    field_lines.extend(f"- {name}: {count}" for name, count in fields["aggregate_counts"].items())
    field_lines.extend(["", "## Case details", ""])
    for case in fields["cases"]:
        field_lines.extend([f"### {case['case_id']}", ""])
        for pipeline, results in case["false_negatives_and_positives"].items():
            field_lines.append(
                f"- {pipeline}: {len(results['false_negatives'])} false negatives, "
                f"{len(results['false_positives'])} false positives"
            )
            if pipeline in {"C2_raw", "C2_final"}:
                field_lines.extend(
                    f"  - FN `{field['key']}` = {field['value']!r}"
                    for field in results["false_negatives"]
                )
                field_lines.extend(
                    f"  - FP `{field['key']}` = {field['value']!r}"
                    for field in results["false_positives"]
                )
        if case["expected_fields_matched_by_C0_but_missed_by_C2"]:
            field_lines.append("- Expected fields matched by C0 but missed by C2:")
            for regression in case["expected_fields_matched_by_C0_but_missed_by_C2"]:
                field = regression["expected_field"]
                reason = f" ({regression['drop_reason']})" if regression.get("drop_reason") else ""
                field_lines.append(
                    f"  - `{field['key']}` = {field['value']!r}: {regression['stage']}{reason}"
                )
        if case["C0_final_fields_missing_from_C2"]:
            field_lines.append("- C0 fields absent from C2 final:")
            for missing in case["C0_final_fields_missing_from_C2"]:
                field_lines.append(
                    f"  - `{missing['key']}` = {missing['value']!r}: "
                    f"{missing['classification']}"
                    + (f" ({missing['c2_drop_reason']})" if missing.get("c2_drop_reason") else "")
                )
        field_lines.append("")
    (output / "field_regressions.md").write_text("\n".join(field_lines), encoding="utf-8")

    medication_lines = [
        "# C2 medication regression diagnostics",
        "",
        f"Cases analyzed: {medications['case_count']}",
        "",
        "## Aggregate counts",
        "",
    ]
    medication_lines.extend(
        f"- {name}: {count}" for name, count in medications["aggregate_counts"].items()
    )
    for case in medications["cases"]:
        medication_lines.extend(["", f"## {case['case_id']}", ""])
        for medication in case["medications"]:
            medication_lines.extend(
                [
                    f"### Expected {medication['expected'].get('medicine_name')}",
                    "",
                    "| Field | Expected | C0 | C1 | C2 raw | C2 final |",
                    "|---|---|---|---|---|---|",
                ]
            )
            for attribute in MEDICATION_ATTRS:
                row = [
                    attribute,
                    repr(medication["expected"].get(attribute)),
                    *(
                        repr(medication["outputs"][pipeline].get(attribute))
                        for pipeline in ("C0_final", "C1_final", "C2_raw", "C2_final")
                    ),
                ]
                medication_lines.append("| " + " | ".join(row) + " |")
            medication_lines.append(
                f"\nExact medication match: {medication['exact_match_by_output']}. "
                f"C2 raw-to-final changed: {medication['C2_raw_to_final_changed_attributes']}; "
                f"formulary candidate count: {len(medication['formulary_candidates'])}."
            )
            for drop in medication["C2_raw_to_final_drops"]:
                medication_lines.append(
                    f"- C2 validator drop `{drop.get('path')}`: "
                    f"{drop.get('original_value')!r} — {drop.get('reason')}."
                )
            for candidate in medication["formulary_candidates"]:
                medication_lines.append(
                    f"- Candidate `{candidate['name']}` source `{candidate['source_id']}`, "
                    f"exact={candidate['exact_match']}, sound-alike={candidate['sound_alike']}, "
                    f"candidate_only={candidate['candidate_only']}."
                )
    (output / "medication_regressions.md").write_text(
        "\n".join(medication_lines) + "\n", encoding="utf-8"
    )

    perf_lines = ["# C2 component performance diagnostics", ""]
    for component, values in performance.items():
        perf_lines.extend([f"## {component.replace('_', ' ').title()}", ""])
        if isinstance(values, dict):
            perf_lines.extend(f"- {key}: {value}" for key, value in values.items())
        else:
            perf_lines.append(f"- {values}")
        perf_lines.append("")
    (output / "performance.md").write_text("\n".join(perf_lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--c0", type=Path, required=True)
    parser.add_argument("--c1", type=Path, required=True)
    parser.add_argument("--c2", type=Path, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "eval" / "results" / "c2_diagnostics",
    )
    args = parser.parse_args()
    cases = load_cases(REPO_ROOT / "eval" / "golden", "dev")
    runs = {
        "C0": _read_run(args.c0),
        "C1": _read_run(args.c1),
        "C2": _read_run(args.c2),
    }
    expected_ids = {case.case_id for case in cases}
    for name, records in runs.items():
        if set(records) != expected_ids:
            raise ValueError(f"{name} run does not contain exactly the configured dev cases")
    fields = _field_diagnostics(cases, runs)
    medications = _medication_diagnostics(cases, runs)
    performance = _performance_diagnostics(runs, args.c2)
    _write_reports(args.output, fields, medications, performance)
    print(f"C2 diagnostic reports written to {args.output}")


if __name__ == "__main__":
    main()
