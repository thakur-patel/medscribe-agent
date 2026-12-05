"""Formulary candidate search that cannot alter extracted prescription values."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from medscribe.schemas import Prescription


class FormularySearch(Protocol):
    def search(self, query: str, *, top_k: int = 5) -> list[dict[str, object]]: ...


@dataclass(frozen=True)
class MedicationCandidateAgent:
    searcher: FormularySearch
    top_k: int = 5

    def run(self, prescription: Prescription | None) -> list[dict]:
        if prescription is None:
            return []
        results = []
        for index, medication in enumerate(prescription.medications):
            name = medication.medicine_name.value
            if not name:
                continue
            results.append(
                {
                    "medication_index": index,
                    "prescribed_name": name,
                    "candidates": self.searcher.search(name, top_k=self.top_k),
                    "candidate_only": True,
                    "automatic_substitution": False,
                }
            )
        return results
