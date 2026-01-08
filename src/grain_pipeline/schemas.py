from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field, ValidationError


class OptionConfig(BaseModel):
    id: str
    label_ko: str
    type: str
    topic_key: Optional[str] = None
    hard_filter_kind: Optional[str] = None


class QuestionConfig(BaseModel):
    id: str
    title: str
    weight: float
    type: str
    options: List[OptionConfig]


class QuestionnaireConfig(BaseModel):
    version: int
    questions: List[QuestionConfig]


class TopicConfig(BaseModel):
    condition_query: str
    templates: List[str]


class TopicsConfig(BaseModel):
    version: int
    topics: Dict[str, TopicConfig]


class PubMedTemplatesConfig(BaseModel):
    version: int
    blocks: Dict[str, str]
    templates: Dict[str, str]


class NutrientAliasesConfig(BaseModel):
    version: int
    aliases: Dict[str, str]


class PipelinePathsConfig(BaseModel):
    questionnaire: str
    topics: str
    pubmed_templates: str
    nutrient_aliases: str
    grain_csv: str
    output_db: str
    reports_dir: str


class PubMedConfig(BaseModel):
    retmax_per_query: int = 25
    sort: str = "relevance"
    entrez_email_env: str = "NCBI_EMAIL"
    entrez_api_key_env: str = "NCBI_API_KEY"
    request_delay_sec_no_key: float = 0.4
    request_delay_sec_with_key: float = 0.12


class LLMConfig(BaseModel):
    provider: str = "openai"
    model: str = "gpt-4o-mini"
    temperature: float = 0.2
    max_output_tokens: int = 800
    enable_llm: bool = True


class ScoringConfig(BaseModel):
    nutrient_standardization: str = "minmax"
    top_n_grains_per_option: int = 15


class ReviewConfig(BaseModel):
    min_papers_per_option: int = 5
    min_relevant_papers_per_option: int = 2
    max_unmapped_ratio_warn: float = 0.5
    sample_claims_per_option: int = 3
    export_csv: bool = True


class PipelineConfig(BaseModel):
    version: int
    paths: PipelinePathsConfig
    pubmed: PubMedConfig
    llm: LLMConfig
    scoring: ScoringConfig
    review: ReviewConfig


class ClaimItem(BaseModel):
    claim_type: str
    term: str
    direction: str
    confidence: float = Field(ge=0, le=1)
    outcome: Optional[str] = None
    evidence_text: Optional[str] = None
    notes: Optional[str] = None


class LLMExtraction(BaseModel):
    pmid: str
    topic_key: str
    is_relevant: bool
    relevance_score: float = Field(ge=0, le=1)
    summary: str
    claims: List[ClaimItem] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)


def validate_llm_output(payload: dict) -> LLMExtraction:
    try:
        return LLMExtraction.model_validate(payload)
    except ValidationError as exc:
        raise ValueError(str(exc)) from exc
