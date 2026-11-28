"""Paths of the local TravelAI mirror (Doc 1 §7). TRAVELAI_DIR overrides the root (tests, Colab Drive)."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TRAVELAI = Path(os.environ.get("TRAVELAI_DIR", REPO_ROOT / "ml" / "TravelAI"))
DOCS = TRAVELAI / "00_docs"
RAW = TRAVELAI / "01_data" / "raw"
INTERIM = TRAVELAI / "01_data" / "interim"
PROCESSED = TRAVELAI / "01_data" / "processed"
FEATURES = TRAVELAI / "02_features"
MODELS = TRAVELAI / "03_models"
NOTEBOOKS = TRAVELAI / "04_notebooks"
LOGS = TRAVELAI / "05_logs"
BUNDLE = TRAVELAI / "06_serving_bundle"
CONTRACTS = REPO_ROOT / "contracts" / "models"

# registry key -> folder under 03_models (Doc 1 §7 names the ranker folder "ranker")
MODEL_DIRS = {"rank": "ranker"}
REGISTRY_KEY = {"ranker": "rank"}


def today() -> str:
    return dt.date.today().isoformat()


def model_dir(model: str) -> Path:
    return MODELS / MODEL_DIRS.get(model, model)
