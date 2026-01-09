from __future__ import annotations

import logging
from typing import Dict, List

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from grain_pipeline.models import ClaimItemModel, MappedClaimItem, Nutrient
from grain_pipeline.utils import normalize_key, normalize_label

logger = logging.getLogger(__name__)


def map_claim_items(session: Session, aliases: Dict[str, str], fuzzy_threshold: int = 90) -> None:
    nutrients = session.scalars(select(Nutrient)).all()
    nutrient_by_key = {nut.key: nut for nut in nutrients}
    nutrient_labels = {nut.id: normalize_label(nut.label_raw) for nut in nutrients}
    normalized_aliases = {normalize_key(key): normalize_key(value) for key, value in aliases.items()}

    claims = session.scalars(select(ClaimItemModel)).all()
    for claim in claims:
        existing = session.scalar(
            select(MappedClaimItem).where(MappedClaimItem.claim_item_id == claim.id)
        )
        if existing:
            continue
        if claim.claim_type != "nutrient":
            session.add(
                MappedClaimItem(
                    claim_item_id=claim.id,
                    mapped_nutrient_id=None,
                    mapped_by="none",
                    mapped_confidence=0,
                    mapping_notes="Non-nutrient claim",
                )
            )
            continue

        normalized_term = normalize_key(claim.term)
        if normalized_term in nutrient_by_key:
            session.add(
                MappedClaimItem(
                    claim_item_id=claim.id,
                    mapped_nutrient_id=nutrient_by_key[normalized_term].id,
                    mapped_by="exact",
                    mapped_confidence=1.0,
                    mapping_notes=None,
                )
            )
            continue

        alias_key = normalized_aliases.get(normalize_key(claim.term))
        if alias_key and alias_key in nutrient_by_key:
            session.add(
                MappedClaimItem(
                    claim_item_id=claim.id,
                    mapped_nutrient_id=nutrient_by_key[alias_key].id,
                    mapped_by="alias",
                    mapped_confidence=0.95,
                    mapping_notes=None,
                )
            )
            continue

        best_match = None
        best_score = 0
        for nutrient_id, label in nutrient_labels.items():
            score = fuzz.ratio(normalize_label(claim.term), label)
            if score > best_score:
                best_score = score
                best_match = nutrient_id
        if best_match and best_score >= fuzzy_threshold:
            session.add(
                MappedClaimItem(
                    claim_item_id=claim.id,
                    mapped_nutrient_id=best_match,
                    mapped_by="fuzzy",
                    mapped_confidence=best_score / 100.0,
                    mapping_notes=f"fuzzy score {best_score}",
                )
            )
        else:
            session.add(
                MappedClaimItem(
                    claim_item_id=claim.id,
                    mapped_nutrient_id=None,
                    mapped_by="none",
                    mapped_confidence=0,
                    mapping_notes="No match",
                )
            )
