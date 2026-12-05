"""C2 adapter for the existing C1 pipeline, with separate model routing."""

from __future__ import annotations

from dataclasses import dataclass, replace

from medscribe.llm import LLM, LLMResponse, Message
from medscribe.pipeline.c1 import C1DraftResult, draft_c1
from medscribe.schemas import Transcript


class _RoutedC1LLM:
    def __init__(self, extraction: LLM, semantic: LLM | None):
        self._extraction = extraction
        self._semantic = semantic

    def complete(self, messages: list[Message]) -> LLMResponse:
        return self._extraction.complete(messages)

    def complete_semantic(self, messages: list[Message]) -> LLMResponse:
        provider = self._semantic or self._extraction
        complete_semantic = getattr(provider, "complete_semantic", None)
        if not callable(complete_semantic):
            raise RuntimeError("configured LLM does not support semantic verification")
        return complete_semantic(messages)


@dataclass(frozen=True)
class C1Adapter:
    """Calls C1 without changing its prompt, validators, or prescription semantics."""

    extraction_llm: LLM
    prompt_template: str
    semantic_llm: LLM | None = None
    semantic_verification: bool = True

    def with_style_hints(self, hints: str) -> C1Adapter:
        """A copy whose prompt ends with the doctor's formatting hints (empty hints: no change)."""
        if not hints:
            return self
        return replace(self, prompt_template=f"{self.prompt_template}\n\n{hints}")

    def run(self, transcript: Transcript) -> C1DraftResult:
        routed_llm = _RoutedC1LLM(self.extraction_llm, self.semantic_llm)
        return draft_c1(
            transcript,
            routed_llm,
            self.prompt_template,
            semantic_verification=self.semantic_verification,
        )
