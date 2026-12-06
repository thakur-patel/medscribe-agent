"""One budget for every agent run, enforced in code.

The same `Budget` numbers apply to the single agent and to the whole team (all specialists
share one meter). When a limit is hit the run ends with the fields it already has. Fields that
were not proposed stay empty and flagged `missing`. Nothing is filled in.
"""

from __future__ import annotations

import time
from typing import Any

from pydantic import BaseModel, ConfigDict


class Budget(BaseModel):
    """Hard limits for one case. Defaults come from configs/team.yaml."""

    model_config = ConfigDict(extra="forbid")

    max_llm_calls: int = 12
    max_tool_calls: int = 80
    max_input_tokens: int = 80_000
    max_wall_s: float = 180.0


def estimate_tokens(messages: list[dict[str, str]]) -> int:
    """Cheap upper-ish estimate (4 characters per token), used before a call is made."""
    return sum(len(m.get("content", "")) for m in messages) // 4 + 1


class BudgetMeter:
    """Counts what a run has used. Serializable, so graph nodes can pass it through state."""

    def __init__(self, budget: Budget, used: dict[str, Any] | None = None) -> None:
        self.budget = budget
        used = used or {}
        self.llm_calls = int(used.get("llm_calls", 0))
        self.tool_calls = int(used.get("tool_calls", 0))
        self.input_tokens = int(used.get("input_tokens", 0))
        self.output_tokens = int(used.get("output_tokens", 0))
        self.cost_usd = float(used.get("cost_usd", 0.0))
        self._elapsed_before = float(used.get("elapsed_s", 0.0))
        self._started = time.monotonic()
        self.exhausted_reason: str | None = used.get("exhausted_reason")

    @property
    def elapsed_s(self) -> float:
        return self._elapsed_before + (time.monotonic() - self._started)

    def to_dict(self) -> dict[str, Any]:
        return {
            "llm_calls": self.llm_calls,
            "tool_calls": self.tool_calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cost_usd": self.cost_usd,
            "elapsed_s": round(self.elapsed_s, 4),
            "exhausted_reason": self.exhausted_reason,
        }

    def check_llm(self, next_input_tokens: int = 0) -> str | None:
        """Return the reason no further model call may be made, or None."""
        b = self.budget
        reason = None
        if self.llm_calls >= b.max_llm_calls:
            reason = "max_llm_calls"
        elif self.input_tokens + next_input_tokens > b.max_input_tokens:
            reason = "max_input_tokens"
        elif self.elapsed_s >= b.max_wall_s:
            reason = "max_wall_s"
        if reason:
            self.exhausted_reason = self.exhausted_reason or reason
        return reason

    def check_tool(self) -> str | None:
        reason = None
        if self.tool_calls >= self.budget.max_tool_calls:
            reason = "max_tool_calls"
        elif self.elapsed_s >= self.budget.max_wall_s:
            reason = "max_wall_s"
        if reason:
            self.exhausted_reason = self.exhausted_reason or reason
        return reason

    def charge_llm(self, input_tokens: int, output_tokens: int, cost_usd: float) -> None:
        self.llm_calls += 1
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.cost_usd += cost_usd

    def charge_tool(self) -> None:
        self.tool_calls += 1
