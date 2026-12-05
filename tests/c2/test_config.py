from __future__ import annotations

import pytest
from pydantic import ValidationError

from medscribe.c2_config import C2Config, load_c2_config
from medscribe.config import load_config


def test_c2_config_loads_without_changing_c0_default_model():
    c2 = load_c2_config()
    existing = load_config()

    assert c2.pipeline == "c2"
    assert c2.models.extraction == "default"
    assert c2.features.doctor_approval_required is True
    assert existing.model("default").id == "openai/gpt-4.1-mini"
    assert existing.model("default").temperature == 0
    assert existing.prompt("c1_extract").version == "v2"
    assert existing.prompt("c2_extract").version == "v1"
    assert "These instructions supplement" in existing.prompt("c2_extract").text


def test_c2_config_rejects_empty_retrieval_weights():
    payload = load_c2_config().model_dump()
    payload["retrieval"]["lexical_weight"] = 0
    payload["retrieval"]["vector_weight"] = 0

    with pytest.raises(ValidationError, match="at least one retrieval weight"):
        C2Config.model_validate(payload)
