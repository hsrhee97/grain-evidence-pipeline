from __future__ import annotations

import json
import logging
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from grain_pipeline.models import (
    ClaimItemModel,
    ExtractedClaim,
    Grain,
    MappedClaimItem,
    Nutrient,
    Option,
    OptionGrainScore,
    OptionNutrientProfile,
    OptionPaper,
)
from grain_pipeline.utils import ensure_dir

logger = logging.getLogger(__name__)


def generate_review_report(
    session: Session,
    run_id: str,
    reports_dir: str,
    min_papers: int,
    min_relevant: int,
    max_unmapped_ratio: float,
    sample_claims: int,
    export_csv: bool,
) -> None:
    target_dir = ensure_dir(str(Path(reports_dir) / run_id))

    option_rows = session.scalars(select(Option)).all()
    nutrient_map = {nut.id: nut.label_raw for nut in session.scalars(select(Nutrient)).all()}
    grain_map = {grain.id: grain.food_name for grain in session.scalars(select(Grain)).all()}

    summary_records = []
    report_payload = {"run_id": run_id, "generated_at": datetime.now(timezone.utc).isoformat(), "options": {}}

    for option in option_rows:
        papers_total = session.scalar(
            select(func.count()).select_from(OptionPaper).where(
                OptionPaper.run_id == run_id, OptionPaper.option_id == option.id
            )
        )
        relevant_papers = session.scalar(
            select(func.count()).select_from(ExtractedClaim).where(
                ExtractedClaim.run_id == run_id,
                ExtractedClaim.option_id == option.id,
                ExtractedClaim.is_relevant.is_(True),
            )
        )
        total_claims = session.scalar(
            select(func.count()).select_from(ClaimItemModel).join(
                ExtractedClaim, ClaimItemModel.extracted_claim_id == ExtractedClaim.id
            ).where(
                ExtractedClaim.run_id == run_id,
                ExtractedClaim.option_id == option.id,
            )
        )
        mapped_claims = session.scalar(
            select(func.count()).select_from(MappedClaimItem).join(
                ClaimItemModel, MappedClaimItem.claim_item_id == ClaimItemModel.id
            ).join(
                ExtractedClaim, ClaimItemModel.extracted_claim_id == ExtractedClaim.id
            ).where(
                ExtractedClaim.run_id == run_id,
                ExtractedClaim.option_id == option.id,
                MappedClaimItem.mapped_nutrient_id.is_not(None),
            )
        )
        unmapped_claims = session.scalar(
            select(func.count()).select_from(MappedClaimItem).join(
                ClaimItemModel, MappedClaimItem.claim_item_id == ClaimItemModel.id
            ).join(
                ExtractedClaim, ClaimItemModel.extracted_claim_id == ExtractedClaim.id
            ).where(
                ExtractedClaim.run_id == run_id,
                ExtractedClaim.option_id == option.id,
                MappedClaimItem.mapped_nutrient_id.is_(None),
                ClaimItemModel.claim_type == "nutrient",
            )
        )
        unmapped_ratio = (unmapped_claims / total_claims) if total_claims else 0

        top_pos = session.execute(
            select(Nutrient.label_raw, OptionNutrientProfile.score_raw)
            .select_from(OptionNutrientProfile)
            .join(Nutrient, OptionNutrientProfile.nutrient_id == Nutrient.id)
            .where(
                OptionNutrientProfile.run_id == run_id,
                OptionNutrientProfile.option_id == option.id,
            )
            .order_by(OptionNutrientProfile.score_raw.desc())
            .limit(5)
        ).all()
        top_neg = session.execute(
            select(Nutrient.label_raw, OptionNutrientProfile.score_raw)
            .select_from(OptionNutrientProfile)
            .join(Nutrient, OptionNutrientProfile.nutrient_id == Nutrient.id)
            .where(
                OptionNutrientProfile.run_id == run_id,
                OptionNutrientProfile.option_id == option.id,
            )
            .order_by(OptionNutrientProfile.score_raw.asc())
            .limit(5)
        ).all()
        contradictions = session.execute(
            select(Nutrient.label_raw)
            .select_from(OptionNutrientProfile)
            .join(Nutrient, OptionNutrientProfile.nutrient_id == Nutrient.id)
            .where(
                OptionNutrientProfile.run_id == run_id,
                OptionNutrientProfile.option_id == option.id,
                OptionNutrientProfile.contradiction_flag.is_(True),
            )
        ).scalars().all()

        top_grains = session.execute(
            select(OptionGrainScore.grain_id, OptionGrainScore.score)
            .where(
                OptionGrainScore.run_id == run_id,
                OptionGrainScore.option_id == option.id,
            )
            .order_by(OptionGrainScore.score.desc())
            .limit(5)
        ).all()
        bottom_grains = session.execute(
            select(OptionGrainScore.grain_id, OptionGrainScore.score)
            .where(
                OptionGrainScore.run_id == run_id,
                OptionGrainScore.option_id == option.id,
            )
            .order_by(OptionGrainScore.score.asc())
            .limit(5)
        ).all()

        claim_samples = session.execute(
            select(
                ClaimItemModel.term,
                ClaimItemModel.direction,
                ClaimItemModel.confidence,
                ClaimItemModel.evidence_text,
                ExtractedClaim.pmid,
            )
            .join(ExtractedClaim, ClaimItemModel.extracted_claim_id == ExtractedClaim.id)
            .where(
                ExtractedClaim.run_id == run_id,
                ExtractedClaim.option_id == option.id,
            )
            .limit(sample_claims)
        ).all()

        summary_records.append(
            {
                "option_id": option.id,
                "papers_total": papers_total,
                "relevant_papers": relevant_papers,
                "total_claims": total_claims,
                "mapped_claims": mapped_claims,
                "unmapped_claims": unmapped_claims,
                "unmapped_ratio": unmapped_ratio,
            }
        )

        report_payload["options"][option.id] = {
            "label_ko": option.label_ko,
            "papers_total": papers_total,
            "relevant_papers": relevant_papers,
            "total_claims": total_claims,
            "mapped_claims": mapped_claims,
            "unmapped_claims": unmapped_claims,
            "unmapped_ratio": unmapped_ratio,
            "top_positive_nutrients": [{"nutrient": n, "score": s} for n, s in top_pos],
            "top_negative_nutrients": [{"nutrient": n, "score": s} for n, s in top_neg],
            "contradictions": contradictions,
            "top_grains": [
                {"grain": grain_map.get(gid, str(gid)), "score": score} for gid, score in top_grains
            ],
            "bottom_grains": [
                {"grain": grain_map.get(gid, str(gid)), "score": score} for gid, score in bottom_grains
            ],
            "sample_claims": [
                {
                    "term": term,
                    "direction": direction,
                    "confidence": confidence,
                    "evidence_text": evidence_text,
                    "pmid": pmid,
                }
                for term, direction, confidence, evidence_text, pmid in claim_samples
            ],
            "warnings": {
                "low_papers": papers_total < min_papers,
                "low_relevant": relevant_papers < min_relevant,
                "high_unmapped": unmapped_ratio > max_unmapped_ratio,
            },
        }

    summary_df = pd.DataFrame(summary_records)
    if export_csv:
        summary_df.to_csv(target_dir / "option_summary.csv", index=False)

    unmapped = session.execute(
        select(ClaimItemModel.term)
        .join(MappedClaimItem, MappedClaimItem.claim_item_id == ClaimItemModel.id)
        .join(ExtractedClaim, ClaimItemModel.extracted_claim_id == ExtractedClaim.id)
        .where(
            ExtractedClaim.run_id == run_id,
            MappedClaimItem.mapped_nutrient_id.is_(None),
            ClaimItemModel.claim_type == "nutrient",
        )
    ).scalars().all()
    if export_csv:
        pd.DataFrame({"term": unmapped}).to_csv(target_dir / "unmapped_nutrients.csv", index=False)

    (target_dir / "review.json").write_text(
        json.dumps(report_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    md_lines = [
        f"# Review Report ({run_id})",
        f"Generated at: {report_payload['generated_at']}",
        "",
    ]
    for option_id, payload in report_payload["options"].items():
        md_lines.append(f"## {option_id} - {payload['label_ko']}")
        md_lines.append(
            f"Papers: {payload['papers_total']} (relevant {payload['relevant_papers']}) | "
            f"Claims: {payload['total_claims']} | Unmapped ratio: {payload['unmapped_ratio']:.2f}"
        )
        md_lines.append("### Top Positive Nutrients")
        for item in payload["top_positive_nutrients"]:
            md_lines.append(f"- {item['nutrient']}: {item['score']:.2f}")
        md_lines.append("### Top Negative Nutrients")
        for item in payload["top_negative_nutrients"]:
            md_lines.append(f"- {item['nutrient']}: {item['score']:.2f}")
        if payload["contradictions"]:
            md_lines.append("### Contradictions")
            for item in payload["contradictions"]:
                md_lines.append(f"- {item}")
        md_lines.append("### Top Grains")
        for item in payload["top_grains"]:
            md_lines.append(f"- {item['grain']}: {item['score']:.2f}")
        md_lines.append("### Bottom Grains")
        for item in payload["bottom_grains"]:
            md_lines.append(f"- {item['grain']}: {item['score']:.2f}")
        md_lines.append("### Sample Claims")
        for item in payload["sample_claims"]:
            md_lines.append(
                f"- PMID {item['pmid']}: {item['term']} ({item['direction']}, {item['confidence']:.2f})"
            )
            if item["evidence_text"]:
                md_lines.append(f"  - {item['evidence_text']}")
        md_lines.append("")

    (target_dir / "review.md").write_text("\n".join(md_lines), encoding="utf-8")
    logger.info("Review report saved to %s", target_dir)
