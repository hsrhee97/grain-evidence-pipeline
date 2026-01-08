from __future__ import annotations

import logging
import re
from typing import Dict, Iterable, Tuple

import chardet
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from grain_pipeline.models import Grain, GrainNutrient, Nutrient
from grain_pipeline.utils import normalize_key

logger = logging.getLogger(__name__)

META_COLUMNS = {
    "식품군": "food_group",
    "식품명": "food_name",
    "통칭": "alias_name",
    "최대 함량": "max_mix_ratio_raw",
    "익음": "cookability",
    "찰기": "stickiness",
    "출처": "source",
}

UNIT_PATTERN = re.compile(r"(kcal|g|mg|µg|ug|mcg|iu|ml|%)", re.IGNORECASE)


def detect_encoding(path: str) -> str:
    raw = open(path, "rb").read(10000)
    result = chardet.detect(raw)
    encoding = result.get("encoding") or "utf-8"
    return encoding


def read_csv_with_encoding(path: str) -> pd.DataFrame:
    try:
        return pd.read_csv(path, encoding="utf-8", dtype=str)
    except UnicodeDecodeError:
        encoding = detect_encoding(path)
        return pd.read_csv(path, encoding=encoding, dtype=str)


def _is_unit_row(row: pd.Series) -> bool:
    if row.isna().all():
        return False
    unit_like = row.dropna().astype(str).apply(lambda x: bool(UNIT_PATTERN.search(x)))
    return unit_like.sum() >= 3


def _standardize_missing(df: pd.DataFrame) -> pd.DataFrame:
    return df.replace({"-": pd.NA, "--": pd.NA, "": pd.NA})


def _normalize_columns(columns: Iterable[str]) -> Dict[str, str]:
    mapping = {}
    for col in columns:
        mapping[col] = normalize_key(str(col))
    return mapping


def load_grain_csv(session: Session, path: str) -> None:
    df = read_csv_with_encoding(path)
    df = _standardize_missing(df)
    units: Dict[str, str] = {}

    if not df.empty and _is_unit_row(df.iloc[0]):
        unit_row = df.iloc[0]
        for col, value in unit_row.items():
            if pd.isna(value):
                continue
            units[col] = str(value).strip()
        df = df.iloc[1:].reset_index(drop=True)

    column_map = _normalize_columns(df.columns)

    meta_column_keys = {normalize_key(key): value for key, value in META_COLUMNS.items()}
    meta_columns = {}
    for col, normalized in column_map.items():
        if normalized in meta_column_keys:
            meta_columns[col] = meta_column_keys[normalized]

    nutrient_columns = [col for col in df.columns if col not in meta_columns]

    nutrient_records = {}
    existing_nutrients = {nut.key: nut for nut in session.scalars(select(Nutrient)).all()}

    for col in nutrient_columns:
        key = normalize_key(col)
        if key in existing_nutrients:
            nutrient_records[col] = existing_nutrients[key]
            continue
        nutrient = Nutrient(
            key=key,
            label_raw=str(col),
            unit=units.get(col),
            is_numeric=True,
        )
        session.add(nutrient)
        session.flush()
        nutrient_records[col] = nutrient

    for _, row in df.iterrows():
        grain_kwargs = {"food_name": None}
        for col, field in meta_columns.items():
            grain_kwargs[field] = row.get(col)
        if not grain_kwargs.get("food_name") or pd.isna(grain_kwargs.get("food_name")):
            continue
        grain = session.scalar(
            select(Grain).where(
                Grain.food_name == grain_kwargs.get("food_name"),
                Grain.alias_name == grain_kwargs.get("alias_name"),
            )
        )
        if not grain:
            grain = Grain(**grain_kwargs)
            session.add(grain)
            session.flush()

        for col in nutrient_columns:
            nutrient = nutrient_records[col]
            value = row.get(col)
            if value is pd.NA or pd.isna(value):
                parsed = None
            else:
                try:
                    parsed = float(str(value).replace(",", ""))
                except ValueError:
                    parsed = None
            existing = session.scalar(
                select(GrainNutrient).where(
                    GrainNutrient.grain_id == grain.id,
                    GrainNutrient.nutrient_id == nutrient.id,
                )
            )
            if existing:
                existing.value = parsed
            else:
                session.add(
                    GrainNutrient(
                        grain_id=grain.id,
                        nutrient_id=nutrient.id,
                        value=parsed,
                    )
                )

    logger.info("Loaded grain nutrients from %s", path)
