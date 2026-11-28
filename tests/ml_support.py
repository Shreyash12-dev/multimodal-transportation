"""Builds a throw-away TravelAI tree with small trained (simulated) versions of every model, for the training,
serving and model-swap tests. Imports pandas / LightGBM lazily: callers skip when they are not installed."""

from __future__ import annotations

import shutil
from pathlib import Path

from ml.serving.settings import TRAVELAI

SMALL_N = {"crowd": 3000, "delay": 3000, "eta": 3000, "lastmile": 3000, "safety": 3000, "ranker": 2500}
VERSION = "v0.2.0"
SIM_VERSION = "v0.2.0-sim"


def build_trained_travelai(root: Path) -> Path:
    from ml.training import train_crowd, train_delay, train_eta, train_lastmile, train_ranker, train_safety
    from ml.training.compare import compare

    travelai = root / "TravelAI"
    for part in ("03_models", "06_serving_bundle"):  # registry + rules folders only (no local trained runs)
        shutil.copytree(
            TRAVELAI / part, travelai / part, ignore=shutil.ignore_patterns("v0.2*", "registry_staging.json")
        )
    trainers = {
        "crowd": train_crowd,
        "delay": train_delay,
        "eta": train_eta,
        "lastmile": train_lastmile,
        "safety": train_safety,
        "ranker": train_ranker,
    }
    for model, mod in trainers.items():
        folder = mod.train(
            VERSION,
            SMALL_N[model],
            out_root=travelai / "03_models",
            features_dir=root / "02_features",
            make_plots=False,
        )
        compare(folder, logs=root / "05_logs")
    return travelai
