"""Helpers for strict JSON-schema constrained model output."""

from typing import Any

from pydantic import BaseModel


def make_strict(model: type[BaseModel]) -> dict[str, Any]:
    """Return a JSON schema compatible with strict structured outputs."""
    schema = model.model_json_schema()

    def normalize(node: Any) -> None:
        if isinstance(node, dict):
            node.pop("default", None)

            if node.get("type") == "object":
                properties = node.get("properties", {})
                node["required"] = list(properties)
                node["additionalProperties"] = False

            for value in node.values():
                normalize(value)
        elif isinstance(node, list):
            for item in node:
                normalize(item)

    normalize(schema)
    return schema
