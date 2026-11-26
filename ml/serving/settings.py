"""Paths and limits for the ML serving app. Environment variables override the repo-relative defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TRAVELAI = REPO_ROOT / "ml" / "TravelAI"


def _path(env: str, default: Path) -> Path:
    return Path(os.environ.get(env, default))


@dataclass(frozen=True)
class ServingSettings:
    registry_path: Path = field(
        default_factory=lambda: _path("REGISTRY_PATH", TRAVELAI / "03_models" / "registry.json")
    )
    bundle_dir: Path = field(default_factory=lambda: _path("BUNDLE_DIR", TRAVELAI / "06_serving_bundle"))
    models_dir: Path = field(default_factory=lambda: _path("MODELS_DIR", TRAVELAI / "03_models"))
    contracts_dir: Path = field(
        default_factory=lambda: _path("CONTRACTS_DIR", REPO_ROOT / "contracts" / "models")
    )
    predict_timeout_ms: int = field(default_factory=lambda: int(os.environ.get("PREDICT_TIMEOUT_MS", "150")))
