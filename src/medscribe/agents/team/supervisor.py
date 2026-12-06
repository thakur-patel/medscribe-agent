"""Supervisor logic that is plain code: clean up the plan, read hand-offs, decide on a replan.

The plan is written by a model. What counts as a contradiction, and what the replanned step
says, is decided here in code, so the same inputs always give the same replan and every
replan can be tested offline.

Replan triggers, in priority order (one replan per run, the rest are only recorded):
 a. `unrecognised_medicine`: a proposed medicine had no formulary candidate.
 b. `record_conflict`: the patient record contradicts the consultation (an allergy in the
    record against "no allergies", or a prescribed medicine that matches a recorded allergy).
 c. `open_question`: a specialist finished with open questions.
"""

from __future__ import annotations

import re
from typing import Any

from medscribe.agents.team.messages import (
    HandOff,
    Plan,
    PlanOut,
    PlanStep,
    ReplanEvent,
    default_plan,
)
from medscribe.agents.team.roles import INTAKE, MEDICATION, SECTIONS, SPECIALISTS

_NO_ALLERGY = re.compile(
    r"\b(no|nil|none|denies|nka|nkda)\b.*\ballerg|\bno known (drug )?allerg|\bno allerg", re.I
)


def normalise_plan(out: PlanOut) -> Plan:
    """Keep the model's plan if it is sound; repair it in code if not. Never trust blindly."""
    notes: list[str] = []
    by_owner: dict[str, PlanStep] = {}
    for item in out.steps:
        if item.owner in by_owner:
            notes.append(f"dropped a second step for {item.owner}")
            continue
        allowed = set(SECTIONS[item.owner])
        sections = [s for s in item.sections if s in allowed]
        if len(sections) != len(item.sections):
            notes.append(f"removed sections outside {item.owner}'s list")
        by_owner[item.owner] = PlanStep(
            id="",
            owner=item.owner,
            goal=item.goal.strip()[:300] or "Record what the transcript states.",
            sections=sections or list(allowed),
            expected_check=item.expected_check.strip()[:300] or "every field has a quote",
        )
    defaults = default_plan().steps
    for default in defaults:
        if default.owner not in by_owner:
            notes.append(f"added the missing step for {default.owner}")
            by_owner[default.owner] = default
    steps = []
    for i, owner in enumerate(SPECIALISTS, start=1):
        step = by_owner[owner].model_copy(update={"id": f"s{i}"})
        steps.append(step)
    medicines = [m.strip() for m in out.expected_medicines if m.strip()][:12]
    return Plan(source="model", steps=steps, expected_medicines=medicines, notes=notes)


def plan_text_for(plan: Plan, owner: str) -> str:
    step = next((s for s in plan.steps if s.owner == owner and s.status == "pending"), None)
    if step is None:
        return "(no plan step)"
    sections = ", ".join(step.sections)
    return f"- goal: {step.goal}\n- sections: {sections}\n- check: {step.expected_check}"


def _steps_view(plan: Plan) -> list[dict[str, Any]]:
    return [s.model_dump() for s in plan.steps]


def _medicine_names(draft: dict[str, dict]) -> dict[str, str]:
    """path of medicine_name -> value."""
    return {
        p: str(e["value"])
        for p, e in draft.items()
        if re.fullmatch(r"medications\[\d+\]\.medicine_name", p)
    }


def find_unrecognised(draft: dict[str, dict], lookups: list[dict]) -> list[dict]:
    names = _medicine_names(draft)
    found = []
    for path, value in names.items():
        hits = [look for look in lookups if look["name"].casefold() == value.casefold()]
        if hits and not any(h["recognised"] for h in hits):
            found.append({"path": path, "name": value, "candidates": hits[-1]["n"]})
    return found


def find_record_conflicts(draft: dict[str, dict], patient_lookups: list[dict]) -> list[dict]:
    record = next((p for p in patient_lookups if p.get("found")), None)
    if record is None:
        return []
    allergens = [str(a) for a in record.get("allergies", []) if str(a).strip()]
    if not allergens:
        return []
    conflicts: list[dict] = []
    for path, entry in draft.items():
        value = str(entry["value"])
        if re.fullmatch(r"allergies\[\d+\]", path) and _NO_ALLERGY.search(value):
            conflicts.append(
                {
                    "kind": "allergy_denied_in_consultation",
                    "path": path,
                    "record_allergies": allergens,
                    "consultation_value": value,
                }
            )
    for path, name in _medicine_names(draft).items():
        for allergen in allergens:
            a, n = allergen.casefold(), name.casefold()
            if a in n or n in a:
                conflicts.append(
                    {
                        "kind": "medicine_matches_recorded_allergy",
                        "path": path,
                        "record_allergies": [allergen],
                        "consultation_value": name,
                    }
                )
    return conflicts


def decide_replan(
    plan: Plan,
    handoffs: list[HandOff],
    draft: dict[str, dict],
    lookups: list[dict],
    patient_lookups: list[dict],
) -> list[tuple[str, str, dict[str, Any], PlanStep]]:
    """Return every trigger found as (trigger, detail, tool_result, step to add), by priority."""
    found: list[tuple[str, str, dict[str, Any], PlanStep]] = []
    unrecognised = find_unrecognised(draft, lookups)
    if unrecognised:
        names = ", ".join(f"{u['name']} ({u['path']})" for u in unrecognised)
        found.append(
            (
                "unrecognised_medicine",
                f"formulary returned no candidate for: {names}",
                {"tool": "lookup_formulary", "unrecognised": unrecognised},
                PlanStep(
                    id="",
                    owner=MEDICATION,
                    goal=(
                        "Re-read the lines around each unrecognised medicine and flag it for the "
                        "doctor. Keep the doctor's spelling. Do not add or change a drug."
                    ),
                    sections=["medications"],
                    expected_check="each unrecognised medicine is flagged needs_doctor_check",
                    added_by="replan",
                ),
            )
        )
    conflicts = find_record_conflicts(draft, patient_lookups)
    if conflicts:
        found.append(
            (
                "record_conflict",
                f"{len(conflicts)} conflict(s) between the patient record and the consultation",
                {"tool": "get_patient_record", "conflicts": conflicts},
                PlanStep(
                    id="",
                    owner=INTAKE,
                    goal="Flag the conflicting fields for the doctor. The record is never merged.",
                    sections=["allergies", "medications"],
                    expected_check="each conflicting field is flagged needs_doctor_check",
                    executor="code",
                    added_by="replan",
                ),
            )
        )
    for handoff in handoffs:
        if handoff.open_questions:
            found.append(
                (
                    "open_question",
                    f"{handoff.from_agent} returned {len(handoff.open_questions)} open question(s)",
                    {
                        "tool": "finish",
                        "from": handoff.from_agent,
                        "open_questions": handoff.open_questions,
                    },
                    PlanStep(
                        id="",
                        owner=handoff.from_agent,
                        goal="Re-read the lines for these open questions, then propose or leave "
                        "empty: " + " | ".join(handoff.open_questions)[:300],
                        sections=list(SECTIONS[handoff.from_agent]),
                        expected_check="each question is answered with a quote, or left empty",
                        added_by="replan",
                    ),
                )
            )
            break  # one open-question replan is enough; the rest are in the hand-offs
    return found


def make_replan_events(
    plan: Plan,
    found: list[tuple[str, str, dict[str, Any], PlanStep]],
    *,
    enabled: bool,
) -> tuple[Plan, list[ReplanEvent]]:
    """Act on the first trigger if replanning is on. Record all triggers either way."""
    events: list[ReplanEvent] = []
    new_plan = plan
    acted = False
    for trigger, detail, tool_result, step in found:
        before = _steps_view(plan)
        if enabled and not acted:
            step = step.model_copy(update={"id": f"s{len(plan.steps) + 1}"})
            new_plan = plan.model_copy(
                update={"version": plan.version + 1, "steps": [*plan.steps, step]}
            )
            events.append(
                ReplanEvent(
                    trigger=trigger,  # type: ignore[arg-type]
                    detail=detail,
                    tool_result=tool_result,
                    plan_before=before,
                    plan_after=_steps_view(new_plan),
                )
            )
            acted = True
        else:
            note = "replanning is switched off" if not enabled else "replan limit: one per run"
            events.append(
                ReplanEvent(
                    trigger=trigger,  # type: ignore[arg-type]
                    detail=detail,
                    tool_result=tool_result,
                    plan_before=before,
                    plan_after=before,
                    acted=False,
                    note=note,
                )
            )
    return new_plan, events
