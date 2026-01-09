from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from grain_pipeline.llm_client import LLMClient
from grain_pipeline.models import ClaimItemModel, ExtractedClaim, Paper
from grain_pipeline.schemas import LLMConfig, OptionConfig, TopicConfig
from grain_pipeline.utils import normalize_key

logger = logging.getLogger(__name__)


def build_llm_input(
    option_label: str,
    topic_key: str,
    condition_query: str,
    title: str | None,
    abstract: str | None,
) -> str:
    return (
        f"Option: {option_label}\n"
        f"Topic: {topic_key}\n"
        f"Condition query: {condition_query}\n"
        f"Title: {title or ''}\n"
        f"Abstract: {abstract or ''}\n"
    )


def _filter_claims_to_known_nutrients(
    claims: list[dict],
    nutrient_keys: set[str],
    alias_map: dict[str, str],
) -> list[dict]:
    filtered: list[dict] = []
    for claim in claims:
        if claim.get("claim_type") != "nutrient":
            continue
        term = claim.get("term") or ""
        term_key = normalize_key(term)
        if not term_key:
            continue
        if term_key in nutrient_keys:
            filtered.append(claim)
            continue
        alias_key = alias_map.get(term_key)
        if alias_key and alias_key in nutrient_keys:
            filtered.append(claim)
    return filtered


def extract_claims_for_paper(
    session: Session,
    llm: LLMClient | None,
    run_id: str,
    option: OptionConfig,
    topic: TopicConfig,
    paper: Paper,
    model_name: str,
    enable_llm: bool,
    nutrient_keys: set[str] | None = None,
    alias_map: dict[str, str] | None = None,
) -> None:
    existing = session.scalar(
        select(ExtractedClaim).where(
            ExtractedClaim.run_id == run_id,
            ExtractedClaim.option_id == option.id,
            ExtractedClaim.pmid == paper.pmid,
        )
    )
    if existing:
        return

    if not enable_llm:
        payload = {
            "pmid": paper.pmid,
            "topic_key": option.topic_key or "",
            "is_relevant": False,
            "relevance_score": 0,
            "summary": "LLM disabled",
            "claims": [],
            "limitations": ["LLM disabled"],
        }
        extraction = payload
    else:
        if llm is None:
            raise ValueError("LLM client is required when enable_llm is true")
        input_text = build_llm_input(
            option_label=option.label_ko,
            topic_key=option.topic_key or "",
            condition_query=topic.condition_query,
            title=paper.title,
            abstract=paper.abstract,
        )
        extraction = llm.extract(input_text).model_dump()
        if nutrient_keys is not None:
            alias_map = alias_map or {}
            extraction["claims"] = _filter_claims_to_known_nutrients(
                extraction.get("claims", []),
                nutrient_keys,
                alias_map,
            )

    extracted = ExtractedClaim(
        run_id=run_id,
        option_id=option.id,
        pmid=paper.pmid,
        relevance_score=extraction["relevance_score"],
        is_relevant=extraction["is_relevant"],
        model_name=model_name,
        raw_json=json.dumps(extraction, ensure_ascii=False),
        created_at=datetime.now(timezone.utc),
    )
    session.add(extracted)
    session.flush()

    for claim in extraction.get("claims", []):
        session.add(
            ClaimItemModel(
                extracted_claim_id=extracted.id,
                claim_type=claim["claim_type"],
                term=claim["term"],
                direction=claim["direction"],
                confidence=claim["confidence"],
                outcome=claim.get("outcome"),
                evidence_text=claim.get("evidence_text"),
                notes=claim.get("notes"),
            )
        )
