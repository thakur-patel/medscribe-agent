"""Independent, validated loader for C2-specific workflow settings."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from medscribe.config import REPO_ROOT


class C2ModelRoutes(BaseModel):
    extraction: str = "default"
    semantic: str = "semantic"
    medication_explainer: str = "medication_explainer"


class C2EmbeddingsConfig(BaseModel):
    provider: Literal["openrouter"]
    model: str


class C2TranscriptionConfig(BaseModel):
    provider: Literal["openrouter"]
    model: str
    max_file_bytes: int = Field(gt=0, le=100_000_000)


class C2FeatureConfig(BaseModel):
    audio_enabled: bool = True
    formulary_enabled: bool = True
    semantic_verification: bool = True
    doctor_approval_required: bool = True


class C2RetrievalConfig(BaseModel):
    lexical_weight: float = Field(ge=0, le=1)
    vector_weight: float = Field(ge=0, le=1)
    top_k: int = Field(ge=1, le=50)

    @model_validator(mode="after")
    def _weight_sum_is_positive(self) -> C2RetrievalConfig:
        if self.lexical_weight + self.vector_weight <= 0:
            raise ValueError("at least one retrieval weight must be positive")
        return self


class C2MCPConfig(BaseModel):
    formulary_url: str
    patient_records_url: str
    rules_url: str
    prescription_url: str


class C2Config(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    pipeline: Literal["c2"]
    models: C2ModelRoutes
    embeddings: C2EmbeddingsConfig
    transcription: C2TranscriptionConfig
    features: C2FeatureConfig
    retrieval: C2RetrievalConfig
    mcp: C2MCPConfig


def load_c2_config(path: str | Path | None = None) -> C2Config:
    config_path = Path(path) if path is not None else REPO_ROOT / "configs" / "c2.yaml"
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    return C2Config.model_validate(raw)
