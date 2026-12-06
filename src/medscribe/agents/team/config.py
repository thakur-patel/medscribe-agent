"""Loads configs/team.yaml."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from medscribe.agents.team.budget import Budget
from medscribe.config import REPO_ROOT

DEFAULT_TEAM_CONFIG = REPO_ROOT / "configs" / "team.yaml"


class Shares(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan: int = 1
    intake_specialist: int = 3
    medication_specialist: int = 4
    diagnosis_advice_specialist: int = 3
    replan: int = 1


class TeamFeatures(BaseModel):
    model_config = ConfigDict(extra="forbid")

    replan: bool = True


class FormularySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    top_k: int = 5
    lexical_weight: float = 1.0
    vector_weight: float = 0.0


class SingleSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_steps: int = 12


class TeamConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget: Budget = Budget()
    shares: Shares = Shares()
    single: SingleSettings = SingleSettings()
    features: TeamFeatures = TeamFeatures()
    model: str = "default"
    formulary: FormularySettings = FormularySettings()


def load_team_config(path: str | Path = DEFAULT_TEAM_CONFIG) -> TeamConfig:
    return TeamConfig.model_validate(yaml.safe_load(Path(path).read_text()) or {})
