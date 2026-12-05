"""Optional LLM reranker over retrieval candidates. It can only reorder, never add or remove."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace

from pydantic import BaseModel, ValidationError

from medscribe.llm import LLM


class RerankResponse(BaseModel):
    order: list[str]


@dataclass
class LLMReranker:
    llm: LLM
    prompt_template: str
    calls: int = 0
    cost_usd: float = 0.0

    def rerank(self, query: str, candidates: list) -> list:
        if len(candidates) < 2:
            return candidates
        listing = "\n".join(f"{c.source_id}: {c.name}" for c in candidates)
        text = self.prompt_template.replace("{{QUERY}}", query).replace("{{CANDIDATES}}", listing)
        messages = [{"role": "user", "content": text}]
        method = getattr(self.llm, "complete_rerank", None)
        try:
            response = method(messages) if callable(method) else self.llm.complete(messages)
        except Exception:
            return candidates  # a failed call leaves the order alone
        self.calls += 1
        self.cost_usd += response.cost_usd
        try:
            raw = response.text.strip()
            match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", raw, re.DOTALL)
            order = RerankResponse.model_validate(
                json.loads(match.group(1) if match else raw)
            ).order
        except (json.JSONDecodeError, ValidationError):
            return candidates
        by_id = {c.source_id: c for c in candidates}
        ordered_ids: list[str] = []
        for source_id in order:
            if source_id in by_id and source_id not in ordered_ids:
                ordered_ids.append(source_id)  # unknown ids are ignored
        ordered_ids += [c.source_id for c in candidates if c.source_id not in ordered_ids]
        reordered = [by_id[i] for i in ordered_ids]
        if reordered[0].source_id != candidates[0].source_id:
            # A model moved a different entry to the front: a clinician must look at it.
            reordered[0] = replace(reordered[0], clinician_review=True)
        return reordered
