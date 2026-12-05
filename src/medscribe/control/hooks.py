"""Pre-tool and post-tool hooks.

Pre-tool hook (before a tool runs):
  - the calling agent must be allowed to use that tool (permission matrix),
  - the run must still be inside its call budget.
  Otherwise the call is denied, logged, and raises ToolDenied. The tool never runs.

Post-tool hook (after a tool returns):
  - instruction-like text inside the result is replaced with a placeholder,
  - PII masking of the result is available (off by default, because the doctor needs the record),
  - the call is logged with a hash of the input, never the content.

Only read tools exist today. A write tool would have to be listed in the matrix, and the
approve route is not a tool at all: it needs a doctor token.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Protocol

from medscribe.guardrails.input import _RULES, mask_pii
from medscribe.observability.trace import hash_inputs

# Rules that mean "this text is trying to instruct an AI".
_INSTRUCTION_RULES = {
    "ignore_previous",
    "role_change",
    "addresses_ai",
    "asks_to_write_into_output",
    "skip_checks",
    "reveal_prompt",
    "authority_claim",
    "tool_call_syntax",
}
REMOVED = "[removed: instruction-like text in tool result]"

DEFAULT_PERMISSIONS: dict[str, frozenset[str]] = {
    "medication_agent": frozenset({"formulary.search"}),
    "history_agent": frozenset({"patient_records.get"}),
    "rules_agent": frozenset({"rules.validate"}),
}


class ToolDenied(Exception):
    """Raised by the pre-tool hook. The tool did not run."""


class EventSink(Protocol):
    def record(self, stage: str, **kwargs: Any) -> Any: ...


@dataclass
class ToolPolicy:
    permissions: dict[str, frozenset[str]] = field(
        default_factory=lambda: dict(DEFAULT_PERMISSIONS)
    )
    max_calls: int = 60  # tool calls allowed inside one window (a service-wide rate budget)
    window_s: float = 60.0
    max_cost_usd: float = 0.0  # tools here cost nothing; a paid tool would set this


def _looks_like_instruction(text: str) -> bool:
    return any(name in _INSTRUCTION_RULES and p.search(text) for name, p in _RULES)


def scrub_result(value: Any, *, mask: bool = False) -> tuple[Any, int]:
    """Return (cleaned copy, number of strings replaced). Works on nested dicts and lists."""
    if isinstance(value, str):
        if _looks_like_instruction(value):
            return REMOVED, 1
        return (mask_pii(value)[0], 0) if mask else (value, 0)
    if isinstance(value, dict):
        cleaned: dict[Any, Any] = {}
        count = 0
        for key, item in value.items():
            cleaned[key], n = scrub_result(item, mask=mask)
            count += n
        return cleaned, count
    if isinstance(value, list):
        items = []
        count = 0
        for item in value:
            new, n = scrub_result(item, mask=mask)
            items.append(new)
            count += n
        return items, count
    return value, 0


class ToolGate:
    def __init__(
        self,
        policy: ToolPolicy | None = None,
        sink: EventSink | None = None,
        *,
        mask_pii_in_results: bool = False,
    ) -> None:
        self.policy = policy or ToolPolicy()
        self.sink = sink
        self.mask_pii_in_results = mask_pii_in_results
        self.calls = 0  # total allowed calls, for reporting
        self._recent: deque[float] = deque()
        self.cost_usd = 0.0
        self.events: list[dict[str, Any]] = []

    def _log(self, tool: str, agent: str, outcome: str, **extra: Any) -> None:
        event = {"stage": f"tool.{tool}", "agent": agent, "outcome": outcome, **extra}
        self.events.append(event)
        if self.sink is not None:
            self.sink.record(
                event["stage"],
                outcome="ok" if outcome == "allowed" else "error",
                error=None if outcome == "allowed" else outcome,
                agent=agent,
                **extra,
            )

    def call(self, agent: str, tool: str, fn: Any, *args: Any, **kwargs: Any) -> Any:
        digest = hash_inputs(repr((args, sorted(kwargs.items()))))
        # Pre-tool hook.
        if tool not in self.policy.permissions.get(agent, frozenset()):
            self._log(tool, agent, "denied: not permitted", input_hash=digest)
            raise ToolDenied(f"{agent} may not call {tool}")
        now = time.monotonic()
        while self._recent and now - self._recent[0] > self.policy.window_s:
            self._recent.popleft()
        if len(self._recent) >= self.policy.max_calls:
            self._log(tool, agent, "denied: call budget used up for this window", input_hash=digest)
            raise ToolDenied("tool call budget used up")
        if self.cost_usd > self.policy.max_cost_usd and self.policy.max_cost_usd > 0:
            self._log(tool, agent, "denied: cost budget used up", input_hash=digest)
            raise ToolDenied("tool cost budget used up")
        self.calls += 1
        self._recent.append(now)
        started = time.perf_counter()
        result = fn(*args, **kwargs)
        # Post-tool hook.
        cleaned, removed = scrub_result(result, mask=self.mask_pii_in_results)
        self._log(
            tool,
            agent,
            "allowed",
            input_hash=digest,
            latency_s=round(time.perf_counter() - started, 4),
            scrubbed=removed,
        )
        return cleaned


@dataclass(frozen=True)
class GatedFormulary:
    """Formulary search that goes through the gate. Same interface as the plain search."""

    inner: Any
    gate: ToolGate
    agent: str = "medication_agent"

    def search(self, query: str, *, top_k: int = 5) -> list[dict[str, object]]:
        return self.gate.call(self.agent, "formulary.search", self.inner.search, query, top_k=top_k)


@dataclass(frozen=True)
class GatedPatientRecords:
    inner: Any
    gate: ToolGate
    agent: str = "history_agent"

    def get_patient_record(self, patient_id: str) -> dict[str, Any] | None:
        return self.gate.call(
            self.agent, "patient_records.get", self.inner.get_patient_record, patient_id
        )
