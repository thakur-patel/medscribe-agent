"""Payload-bound approval: an approval is valid only for the exact draft content it saw."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def content_hash(draft_id: str, prescription: dict[str, Any] | None) -> str:
    """SHA-256 over the draft id and the canonical JSON of the prescription."""
    payload = json.dumps(
        {"draft_id": draft_id, "prescription": prescription},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
