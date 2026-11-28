"""Model implementations behind /predict/*.

The rules version of every model is the backend stub code itself (app/stubs), packaged here as
RulesPredictor, so stub and rules model can never drift apart. Trained versions are loaded from a registry
folder (<model>/<version>/metadata.json "kind"): kind "lightgbm" -> trained.LightGBMPredictor (boosters +
encoders, features built from the contract input). Anything that cannot load serves the rules version
(Doc 1 §4 rule 4).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Protocol

from app.stubs import RULES_VERSIONS, STUBS

MODEL_NAMES: Final = ("crowd", "delay", "eta", "safety", "lastmile", "fare", "rank")
REQUIRED_FILES: Final = (
    "metadata.json",
    "metrics.json",
    "feature_list.json",
    "input_schema.json",
    "output_schema.json",
)


class Predictor(Protocol):
    @property
    def model(self) -> str: ...

    @property
    def model_version(self) -> str: ...

    @property
    def kind(self) -> str: ...

    def predict(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]: ...


@dataclass(frozen=True)
class RulesPredictor:
    model: str
    model_version: str
    kind: str = "rules"

    @classmethod
    def for_model(cls, model: str) -> RulesPredictor:
        return cls(model=model, model_version=RULES_VERSIONS[model])

    def predict(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return STUBS[self.model](items)


class ModelLoadError(RuntimeError):
    pass


def load_predictor(model: str, version: str, folder: Path) -> Predictor:
    """Build the predictor for a registry version folder. Raises ModelLoadError when it cannot be served."""
    missing = [f for f in REQUIRED_FILES if not (folder / f).exists()]
    if missing:
        raise ModelLoadError(f"{model}/{version}: missing {', '.join(missing)} in {folder}")
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    kind = meta.get("kind", "rules")
    if kind == "rules":
        rules = RulesPredictor.for_model(model)
        if f"{model}-{version}" != rules.model_version:
            raise ModelLoadError(f"{model}/{version}: rules folder does not match stub {rules.model_version}")
        return rules
    if kind == "lightgbm":
        from ml.serving.models.trained import LightGBMPredictor, TrainedLoadError

        if meta.get("model_version") != f"{model}-{version}":
            raise ModelLoadError(f"{model}/{version}: metadata model_version {meta.get('model_version')!r}")
        try:
            return LightGBMPredictor(model, folder, meta)
        except TrainedLoadError as exc:
            raise ModelLoadError(f"{model}/{version}: {exc}") from exc
    raise ModelLoadError(f"{model}/{version}: no loader for kind {kind!r}")
