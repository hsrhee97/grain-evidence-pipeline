from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Iterable, Optional

from rich.logging import RichHandler


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(rich_tracebacks=True)],
    )


def normalize_key(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[()\[\]{}]", "", text)
    text = re.sub(r"[^a-z0-9\s_\-\u3131-\u318E\uAC00-\uD7A3]", "", text)
    text = text.replace("-", " ").replace("_", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text.replace(" ", "_")


def normalize_label(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[()\[\]{}]", "", text)
    text = re.sub(r"[^a-z0-9\s\u3131-\u318E\uAC00-\uD7A3]", "", text)
    return text


def hash_texts(values: Iterable[str]) -> str:
    hasher = hashlib.sha256()
    for value in values:
        hasher.update(value.encode("utf-8"))
    return hasher.hexdigest()


def ensure_dir(path: str) -> Path:
    target = Path(path)
    target.mkdir(parents=True, exist_ok=True)
    return target


def chunk_list(values: list[str], size: int) -> list[list[str]]:
    return [values[i : i + size] for i in range(0, len(values), size)]
