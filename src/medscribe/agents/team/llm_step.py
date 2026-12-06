"""Call a model for one structured agent turn.

Real runs go through `OpenRouterLLM._complete_structured` (strict JSON schema). Tests use
`FakeLLM.complete`, which returns canned text. A model object may also provide its own
`complete_agent(messages, name, schema)`; that wins when present.
"""

from __future__ import annotations

import json
import re
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from medscribe.llm import LLMResponse, Message
from medscribe.pipeline.strict_schema import make_strict

T = TypeVar("T", bound=BaseModel)
_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def complete_structured(
    llm: Any, messages: list[Message], name: str, model: type[BaseModel]
) -> LLMResponse:
    custom = getattr(llm, "complete_agent", None)
    if callable(custom):
        return custom(messages, name, model)
    structured = getattr(llm, "_complete_structured", None)
    if callable(structured):
        return structured(messages, name, make_strict(model))
    return llm.complete(messages)


def parse_model(text: str, model: type[T]) -> T:
    match = _FENCE.match(text)
    if match:
        text = match.group(1)
    try:
        return model.model_validate(json.loads(text))
    except json.JSONDecodeError as exc:
        raise ValueError(f"not valid JSON: {exc}") from exc
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:5]
        )
        raise ValueError(f"does not match the schema: {problems}") from exc
