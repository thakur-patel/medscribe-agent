"""Memory: short-term condensing and a doctor-scoped, doctor-approved style store."""

from medscribe.memory.short_term import condense_transcript
from medscribe.memory.style import (
    CATALOGUE,
    MAX_RULES_PER_DOCTOR,
    StyleMemory,
    StyleRule,
    apply_style,
    edits_needed,
)

__all__ = [
    "CATALOGUE",
    "MAX_RULES_PER_DOCTOR",
    "StyleMemory",
    "StyleRule",
    "apply_style",
    "condense_transcript",
    "edits_needed",
]
