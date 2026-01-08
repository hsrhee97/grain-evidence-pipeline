from __future__ import annotations

import logging
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from grain_pipeline.models import (
    ClaimItemModel,
    ExtractedClaim,
    MappedClaimItem,
    OptionNutrientProfile,
)

logger = logging.getLogger(__name__)

DIRECTION_SCORES = {
    "positive": 1,
    "negative": -1,
    "neutral": 0,
    "mixed": 0,
}


def aggregate_option_profiles(session: Session, run_id: str) -> None:
    rows = session.execute(
        select(
            ExtractedClaim.option_id,
            ExtractedClaim.pmid,
            ExtractedClaim.relevance_score,
            ClaimItemModel.id,
            ClaimItemModel.direction,
            ClaimItemModel.confidence,
            MappedClaimItem.mapped_nutrient_id,
        )
        .join(ClaimItemModel, ClaimItemModel.extracted_claim_id == ExtractedClaim.id)
        .join(MappedClaimItem, MappedClaimItem.claim_item_id == ClaimItemModel.id)
        .where(
            ExtractedClaim.run_id == run_id,
            ClaimItemModel.claim_type == "nutrient",
            MappedClaimItem.mapped_nutrient_id.is_not(None),
        )
    ).all()

    stats: dict[tuple[str, int], dict] = defaultdict(lambda: {
        "score": 0.0,
        "pos_pmids": set(),
        "neg_pmids": set(),
        "conf_sum": 0.0,
        "count": 0,
    })

    for option_id, pmid, relevance_score, _, direction, confidence, nutrient_id in rows:
        key = (option_id, nutrient_id)
        direction_score = DIRECTION_SCORES.get(direction, 0)
        stats[key]["score"] += direction_score * confidence * relevance_score
        stats[key]["conf_sum"] += confidence
        stats[key]["count"] += 1
        if direction == "positive":
            stats[key]["pos_pmids"].add(pmid)
        elif direction == "negative":
            stats[key]["neg_pmids"].add(pmid)

    for (option_id, nutrient_id), data in stats.items():
        pos_count = len(data["pos_pmids"])
        neg_count = len(data["neg_pmids"])
        contradiction = pos_count >= 2 and neg_count >= 2
        avg_conf = data["conf_sum"] / data["count"] if data["count"] else 0

        existing = session.scalar(
            select(OptionNutrientProfile).where(
                OptionNutrientProfile.run_id == run_id,
                OptionNutrientProfile.option_id == option_id,
                OptionNutrientProfile.nutrient_id == nutrient_id,
            )
        )
        if existing:
            existing.score_raw = data["score"]
            existing.evidence_count_pos = pos_count
            existing.evidence_count_neg = neg_count
            existing.avg_claim_confidence = avg_conf
            existing.contradiction_flag = contradiction
        else:
            session.add(
                OptionNutrientProfile(
                    run_id=run_id,
                    option_id=option_id,
                    nutrient_id=nutrient_id,
                    score_raw=data["score"],
                    evidence_count_pos=pos_count,
                    evidence_count_neg=neg_count,
                    avg_claim_confidence=avg_conf,
                    contradiction_flag=contradiction,
                )
            )

    logger.info("Aggregated nutrient profiles for run %s", run_id)
