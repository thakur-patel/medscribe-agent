"""Who may call which tool, and which sections each specialist may write.

This is the permission matrix for the team. The existing `ToolGate` enforces it: a call from an
agent that is not listed for that tool is denied, logged, and never runs.
"""

from __future__ import annotations

from typing import Literal

SUPERVISOR = "supervisor"
INTAKE = "intake_specialist"
MEDICATION = "medication_specialist"
DIAGNOSIS = "diagnosis_advice_specialist"
SINGLE = "single_agent"
SPECIALISTS = (INTAKE, MEDICATION, DIAGNOSIS)

ToolKind = Literal["read", "write"]

# Sections each specialist may propose into. The single agent may write every section.
SECTIONS: dict[str, tuple[str, ...]] = {
    INTAKE: (
        "patient_details",
        "chief_complaints",
        "history_of_present_illness",
        "duration",
        "associated_symptoms",
        "past_medical_history",
        "family_history",
        "personal_history",
        "medication_history",
        "allergies",
        "examination_findings",
    ),
    MEDICATION: ("medications",),
    DIAGNOSIS: ("diagnosis", "investigations", "advice", "follow_up"),
}
ALL_SECTIONS: tuple[str, ...] = tuple(s for sections in SECTIONS.values() for s in sections)
SECTIONS[SINGLE] = ALL_SECTIONS

# tool name -> kind
TOOL_KINDS: dict[str, ToolKind] = {
    "read_lines": "read",
    "search_transcript": "read",
    "lookup_formulary": "read",
    "get_patient_record": "read",
    "propose_field": "write",  # writes to the draft only, never to the final prescription
    "finish": "write",  # ends the loop; changes nothing else
}

_READ = {"read_lines", "search_transcript"}
_END = {"propose_field", "finish"}

TEAM_PERMISSIONS: dict[str, frozenset[str]] = {
    # The supervisor plans and reviews hand-offs. It has no tools at all.
    SUPERVISOR: frozenset(),
    INTAKE: frozenset(_READ | _END | {"get_patient_record"}),
    MEDICATION: frozenset(_READ | _END | {"lookup_formulary"}),
    DIAGNOSIS: frozenset(_READ | _END),
    SINGLE: frozenset(_READ | _END | {"lookup_formulary", "get_patient_record"}),
}
