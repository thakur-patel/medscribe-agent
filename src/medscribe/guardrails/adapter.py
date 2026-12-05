"""A C1 adapter with the guardrails switched on. Same interface as C1Adapter."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from medscribe.agents.c1_adapter import C1Adapter
from medscribe.guardrails.input import (
    SYSTEM_NOTE,
    InputScan,
    mask_pii,
    scan_transcript,
    unmask,
    wrap_flagged_text,
)
from medscribe.guardrails.output import check_output
from medscribe.llm import LLM, LLMResponse, Message
from medscribe.pipeline.c1 import C1DraftResult
from medscribe.schemas import Transcript


@dataclass
class GuardedDraftResult(C1DraftResult):
    guardrail_report: dict = field(default_factory=dict)


class _GuardedLLM:
    """Wraps flagged lines, adds the security note, masks PII on the way out and back in."""

    def __init__(self, inner: LLM, transcript: Transcript, scan: InputScan):
        self._inner = inner
        self._transcript = transcript
        self._scan = scan
        self.masked_tokens = 0

    def _guard(self, messages: list[Message]) -> tuple[list[Message], dict[str, str]]:
        mapping: dict[str, str] = {}
        out: list[Message] = [{"role": "system", "content": SYSTEM_NOTE}]
        for message in messages:
            content = wrap_flagged_text(message["content"], self._transcript, self._scan)
            content, found = mask_pii(content)
            mapping.update(found)
            out.append({**message, "content": content})
        self.masked_tokens += len(mapping)
        return out, mapping

    def complete(self, messages: list[Message]) -> LLMResponse:
        guarded, mapping = self._guard(messages)
        response = self._inner.complete(guarded)
        response.text = unmask(response.text, mapping)
        return response

    def complete_semantic(self, messages: list[Message]) -> LLMResponse:
        method = getattr(self._inner, "complete_semantic", None)
        if not callable(method):
            raise RuntimeError("configured LLM does not support semantic verification")
        guarded, mapping = self._guard(messages)
        response = method(guarded)
        response.text = unmask(response.text, mapping)
        return response


@dataclass(frozen=True)
class GuardedC1Adapter:
    inner: C1Adapter

    def with_style_hints(self, hints: str) -> GuardedC1Adapter:
        return replace(self, inner=self.inner.with_style_hints(hints))

    def run(self, transcript: Transcript) -> GuardedDraftResult:
        scan = scan_transcript(transcript)
        guarded_llm = _GuardedLLM(self.inner.extraction_llm, transcript, scan)
        adapter = C1Adapter(
            extraction_llm=guarded_llm,  # type: ignore[arg-type]
            prompt_template=self.inner.prompt_template,
            semantic_llm=self.inner.semantic_llm,
            semantic_verification=self.inner.semantic_verification,
        )
        result = adapter.run(transcript)
        report: dict = {**scan.to_dict(), "output_actions": []}
        prescription = result.prescription
        if prescription is not None:
            prescription, output_report = check_output(prescription, transcript, scan)
            report["output_actions"] = output_report.actions
        report["masked_tokens"] = guarded_llm.masked_tokens
        return GuardedDraftResult(
            **{k: v for k, v in result.__dict__.items() if k != "prescription"},
            prescription=prescription,
            guardrail_report=report,
        )
