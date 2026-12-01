"""Shared data access for the MCP tools.

All tools read from the synthetic dataset in `backend/data/`. Files are
loaded lazily and cached for the life of the process; the dataset is
generated on first import if it is missing.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"

_cache: dict[str, Any] = {}


def load_json(name: str) -> Any:
    if name not in _cache:
        _cache[name] = json.loads((DATA_DIR / name).read_text(encoding="utf-8"))
    return _cache[name]


def load_sensors() -> pd.DataFrame:
    if "sensors" not in _cache:
        df = pd.read_csv(DATA_DIR / "sensor_logs.csv")
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
        _cache["sensors"] = df
    return _cache["sensors"]


def ensure_data() -> None:
    if not (DATA_DIR / "sensor_logs.csv").exists():
        # Importing the generator module writes the dataset to DATA_DIR.
        import importlib

        importlib.import_module("data.synthetic_dataset")
