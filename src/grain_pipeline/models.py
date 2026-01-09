from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    questionnaire_path: Mapped[str] = mapped_column(String)
    topics_path: Mapped[str] = mapped_column(String)
    grain_csv_path: Mapped[str] = mapped_column(String)
    pubmed_templates_hash: Mapped[str] = mapped_column(String)
    code_version: Mapped[str | None] = mapped_column(String, nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String, nullable=True)
    llm_provider: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="running")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String)
    weight: Mapped[float] = mapped_column(Float)
    type: Mapped[str] = mapped_column(String)


class Option(Base):
    __tablename__ = "options"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    question_id: Mapped[str] = mapped_column(ForeignKey("questions.id"))
    label_ko: Mapped[str] = mapped_column(String)
    type: Mapped[str] = mapped_column(String)
    topic_key: Mapped[str | None] = mapped_column(String, nullable=True)
    hard_filter_kind: Mapped[str | None] = mapped_column(String, nullable=True)


class Grain(Base):
    __tablename__ = "grains"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    food_group: Mapped[str | None] = mapped_column(String, nullable=True)
    food_name: Mapped[str] = mapped_column(String)
    alias_name: Mapped[str | None] = mapped_column(String, nullable=True)
    max_mix_ratio_raw: Mapped[str | None] = mapped_column(String, nullable=True)
    cookability: Mapped[str | None] = mapped_column(String, nullable=True)
    stickiness: Mapped[str | None] = mapped_column(String, nullable=True)
    source: Mapped[str | None] = mapped_column(String, nullable=True)

    __table_args__ = (UniqueConstraint("food_name", "alias_name", name="uq_grain_name"),)


class Nutrient(Base):
    __tablename__ = "nutrients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String, unique=True)
    label_raw: Mapped[str] = mapped_column(String)
    unit: Mapped[str | None] = mapped_column(String, nullable=True)
    is_numeric: Mapped[bool] = mapped_column(Boolean, default=True)


class GrainNutrient(Base):
    __tablename__ = "grain_nutrients"

    grain_id: Mapped[int] = mapped_column(ForeignKey("grains.id"), primary_key=True)
    nutrient_id: Mapped[int] = mapped_column(ForeignKey("nutrients.id"), primary_key=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)


class Paper(Base):
    __tablename__ = "papers"

    pmid: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    abstract: Mapped[str | None] = mapped_column(Text, nullable=True)
    journal: Mapped[str | None] = mapped_column(String, nullable=True)
    year: Mapped[str | None] = mapped_column(String, nullable=True)
    publication_types: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(String, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class OptionPaper(Base):
    __tablename__ = "option_papers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    option_id: Mapped[str] = mapped_column(ForeignKey("options.id"))
    pmid: Mapped[str] = mapped_column(ForeignKey("papers.pmid"))
    query_used: Mapped[str] = mapped_column(Text)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    __table_args__ = (UniqueConstraint("run_id", "option_id", "pmid", name="uq_option_paper"),)


class ExtractedClaim(Base):
    __tablename__ = "extracted_claims"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    option_id: Mapped[str] = mapped_column(ForeignKey("options.id"))
    pmid: Mapped[str] = mapped_column(ForeignKey("papers.pmid"))
    relevance_score: Mapped[float] = mapped_column(Float)
    is_relevant: Mapped[bool] = mapped_column(Boolean)
    model_name: Mapped[str] = mapped_column(String)
    raw_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    __table_args__ = (UniqueConstraint("run_id", "option_id", "pmid", name="uq_extracted_claim"),)


class ClaimItemModel(Base):
    __tablename__ = "claim_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    extracted_claim_id: Mapped[int] = mapped_column(ForeignKey("extracted_claims.id"))
    claim_type: Mapped[str] = mapped_column(String)
    term: Mapped[str] = mapped_column(String)
    direction: Mapped[str] = mapped_column(String)
    confidence: Mapped[float] = mapped_column(Float)
    outcome: Mapped[str | None] = mapped_column(String, nullable=True)
    evidence_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class MappedClaimItem(Base):
    __tablename__ = "mapped_claim_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_item_id: Mapped[int] = mapped_column(ForeignKey("claim_items.id"))
    mapped_nutrient_id: Mapped[int | None] = mapped_column(ForeignKey("nutrients.id"), nullable=True)
    mapped_by: Mapped[str] = mapped_column(String)
    mapped_confidence: Mapped[float] = mapped_column(Float)
    mapping_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (UniqueConstraint("claim_item_id", name="uq_mapped_claim_item"),)


class OptionNutrientProfile(Base):
    __tablename__ = "option_nutrient_profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    option_id: Mapped[str] = mapped_column(ForeignKey("options.id"))
    nutrient_id: Mapped[int] = mapped_column(ForeignKey("nutrients.id"))
    score_raw: Mapped[float] = mapped_column(Float)
    evidence_count_pos: Mapped[int] = mapped_column(Integer)
    evidence_count_neg: Mapped[int] = mapped_column(Integer)
    avg_claim_confidence: Mapped[float] = mapped_column(Float)
    contradiction_flag: Mapped[bool] = mapped_column(Boolean)

    __table_args__ = (
        UniqueConstraint("run_id", "option_id", "nutrient_id", name="uq_option_nutrient_profile"),
    )


class OptionGrainScore(Base):
    __tablename__ = "option_grain_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    option_id: Mapped[str] = mapped_column(ForeignKey("options.id"))
    grain_id: Mapped[int] = mapped_column(ForeignKey("grains.id"))
    score: Mapped[float] = mapped_column(Float)
    top_contributing_nutrients: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("run_id", "option_id", "grain_id", name="uq_option_grain_score"),
    )
