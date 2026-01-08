from __future__ import annotations

import json
import logging
from typing import Dict

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from grain_pipeline.models import GrainNutrient, OptionGrainScore, OptionNutrientProfile

logger = logging.getLogger(__name__)


def _standardize(df: pd.DataFrame, method: str) -> pd.DataFrame:
    if method == "zscore":
        return (df - df.mean()) / df.std(ddof=0)
    min_vals = df.min()
    max_vals = df.max()
    return (df - min_vals) / (max_vals - min_vals)


def score_grains(session: Session, run_id: str, method: str) -> None:
    grain_nutrients = session.execute(
        select(GrainNutrient.grain_id, GrainNutrient.nutrient_id, GrainNutrient.value)
    ).all()
    if not grain_nutrients:
        logger.warning("No grain nutrients to score")
        return
    df = pd.DataFrame(grain_nutrients, columns=["grain_id", "nutrient_id", "value"])
    pivot = df.pivot(index="grain_id", columns="nutrient_id", values="value")
    standardized = _standardize(pivot, method=method)

    profiles = session.execute(
        select(
            OptionNutrientProfile.option_id,
            OptionNutrientProfile.nutrient_id,
            OptionNutrientProfile.score_raw,
        ).where(OptionNutrientProfile.run_id == run_id)
    ).all()
    if not profiles:
        logger.warning("No nutrient profiles to score grains")
        return

    profile_df = pd.DataFrame(profiles, columns=["option_id", "nutrient_id", "score_raw"])

    for option_id, group in profile_df.groupby("option_id"):
        scores = {}
        for nutrient_id, score_raw in group[["nutrient_id", "score_raw"]].itertuples(index=False):
            if nutrient_id not in standardized.columns:
                continue
            scores[nutrient_id] = score_raw
        if not scores:
            continue
        weighted = standardized[list(scores.keys())].mul(pd.Series(scores), axis=1)
        grain_scores = weighted.sum(axis=1)
        for grain_id, score in grain_scores.items():
            contributions = weighted.loc[grain_id].sort_values(ascending=False)
            top_contrib = contributions.head(5).to_dict()
            existing = session.scalar(
                select(OptionGrainScore).where(
                    OptionGrainScore.run_id == run_id,
                    OptionGrainScore.option_id == option_id,
                    OptionGrainScore.grain_id == grain_id,
                )
            )
            if existing:
                existing.score = float(score)
                existing.top_contributing_nutrients = json.dumps(top_contrib)
            else:
                session.add(
                    OptionGrainScore(
                        run_id=run_id,
                        option_id=option_id,
                        grain_id=grain_id,
                        score=float(score),
                        top_contributing_nutrients=json.dumps(top_contrib),
                    )
                )

    logger.info("Scored grains for run %s", run_id)
