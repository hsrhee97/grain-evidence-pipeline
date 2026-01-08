from __future__ import annotations

from pathlib import Path
from typing import Any, Type, TypeVar

import yaml

from grain_pipeline.schemas import (
    NutrientAliasesConfig,
    PipelineConfig,
    PubMedTemplatesConfig,
    QuestionnaireConfig,
    TopicsConfig,
)

T = TypeVar("T")


def _load_yaml(path: str) -> dict:
    data = Path(path).read_text(encoding="utf-8")
    return yaml.safe_load(data)


def load_config(path: str, model: Type[T]) -> T:
    payload = _load_yaml(path)
    return model.model_validate(payload)


def load_pipeline_config(path: str) -> PipelineConfig:
    return load_config(path, PipelineConfig)


def load_questionnaire(path: str) -> QuestionnaireConfig:
    return load_config(path, QuestionnaireConfig)


def load_topics(path: str) -> TopicsConfig:
    return load_config(path, TopicsConfig)


def load_pubmed_templates(path: str) -> PubMedTemplatesConfig:
    return load_config(path, PubMedTemplatesConfig)


def load_aliases(path: str) -> NutrientAliasesConfig:
    return load_config(path, NutrientAliasesConfig)
