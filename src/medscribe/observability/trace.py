"""JSONL run traces.

One line per event: a model call or a whole case. Fields:
run_id, ts, case_id, stage, input_hash, model, input_tokens, output_tokens, cost_usd,
latency_s, outcome ("ok" or "error"), error, extra.

Inputs are stored as a short hash, never as text, so a trace holds no patient content.
A trace file is written to traces/<run_id>.jsonl (gitignored). If the LANGFUSE_PUBLIC_KEY and
LANGFUSE_SECRET_KEY variables are set and the `langfuse` package is installed, events are also
forwarded there. That exporter is off by default and tests never need it.
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import os
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from medscribe.config import REPO_ROOT
from medscribe.llm import LLM, LLMResponse, Message

# The case being processed. The eval runner sets it so model calls can name their case.
current_case: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "current_case", default=None
)


def hash_inputs(messages: list[Message] | str) -> str:
    text = messages if isinstance(messages, str) else json.dumps(messages, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class LangfuseExporter:
    """Optional. Only built when keys are present. Failures never reach the pipeline."""

    def __init__(self) -> None:
        from langfuse import Langfuse  # type: ignore[import-not-found]

        self._client = Langfuse()

    def export(self, event: dict[str, Any]) -> None:
        try:
            self._client.trace(
                name=f"{event['stage']}",
                id=None,
                metadata={k: v for k, v in event.items() if k not in {"extra"}},
            )
        except Exception:  # an exporter must never break a run
            pass


def _maybe_langfuse() -> LangfuseExporter | None:
    if not (os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY")):
        return None
    try:
        return LangfuseExporter()
    except Exception:
        return None


class TraceWriter:
    def __init__(self, run_id: str, directory: Path | None = None, *, export: bool = True):
        self.run_id = run_id
        directory = directory or REPO_ROOT / "traces"
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / f"{run_id}.jsonl"
        self._lock = threading.Lock()
        self._exporter = _maybe_langfuse() if export else None

    def record(
        self,
        stage: str,
        *,
        case_id: str | None = None,
        input_hash: str | None = None,
        model: str | None = None,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
        latency_s: float = 0.0,
        outcome: str = "ok",
        error: str | None = None,
        **extra: Any,
    ) -> dict[str, Any]:
        event = {
            "run_id": self.run_id,
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "case_id": case_id if case_id is not None else current_case.get(),
            "stage": stage,
            "input_hash": input_hash,
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": cost_usd,
            "latency_s": round(latency_s, 4),
            "outcome": outcome,
            "error": error,
            "extra": extra,
        }
        with self._lock, self.path.open("a") as fh:
            fh.write(json.dumps(event, default=str) + "\n")
        if self._exporter is not None:
            self._exporter.export(event)
        return event


def read_trace(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


class TracingLLM:
    """Wraps any LLM and writes one trace event per call. Behaviour is unchanged."""

    def __init__(self, inner: LLM, writer: TraceWriter, stage: str = "llm"):
        self._inner = inner
        self._writer = writer
        self._stage = stage

    def _call(self, name: str, fn: Any, messages: list[Message]) -> LLMResponse:
        started = time.perf_counter()
        try:
            response = fn(messages)
        except Exception as exc:
            self._writer.record(
                f"{self._stage}.{name}",
                input_hash=hash_inputs(messages),
                latency_s=time.perf_counter() - started,
                outcome="error",
                error=f"{type(exc).__name__}: {exc}"[:300],
            )
            raise
        self._writer.record(
            f"{self._stage}.{name}",
            input_hash=hash_inputs(messages),
            model=response.model,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            cost_usd=response.cost_usd,
            latency_s=response.latency_s or (time.perf_counter() - started),
        )
        return response

    def complete(self, messages: list[Message]) -> LLMResponse:
        return self._call("complete", self._inner.complete, messages)

    def __getattr__(self, name: str) -> Any:
        # Pass through optional methods such as complete_semantic, traced the same way.
        attr = getattr(self._inner, name)
        if name == "complete_semantic" and callable(attr):
            return lambda messages: self._call("semantic", attr, messages)
        return attr
