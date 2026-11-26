"""Registry-driven loading (Doc 1 §7): registry.json says which version is current; the folder comes from
06_serving_bundle (approved copies), else 03_models. Anything that fails to load serves the rules version."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ml.serving.models import MODEL_NAMES, ModelLoadError, Predictor, RulesPredictor, load_predictor
from ml.serving.settings import ServingSettings

log = logging.getLogger("ml.serving")

# registry key -> folder name under 03_models / 06_serving_bundle
MODEL_DIRS = {"rank": "ranker"}


@dataclass
class ModelSlot:
    model: str
    rules: Predictor
    primary: Predictor
    registry_current: str | None = None
    registry_previous: str | None = None
    load_error: str | None = None
    fallbacks: int = 0

    def status(self) -> dict[str, Any]:
        return {
            "current": self.registry_current,
            "previous": self.registry_previous,
            "serving": self.primary.model_version,
            "kind": self.primary.kind,
            "rules_version": self.rules.model_version,
            "load_error": self.load_error,
            "fallbacks_since_start": self.fallbacks,
        }


@dataclass
class Registry:
    raw: dict[str, Any]
    slots: dict[str, ModelSlot] = field(default_factory=dict)


def read_registry(path: Path) -> dict[str, Any]:
    if not path.exists():
        log.warning("registry_missing path=%s; serving rules versions", path)
        return {}
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def version_folder(settings: ServingSettings, model: str, version: str) -> Path:
    name = MODEL_DIRS.get(model, model)
    for base in (settings.bundle_dir, settings.models_dir):
        folder = base / name / version
        if folder.exists():
            return folder
    return settings.bundle_dir / name / version


def load_registry(settings: ServingSettings) -> Registry:
    raw = read_registry(settings.registry_path)
    reg = Registry(raw=raw)
    for model in MODEL_NAMES:
        rules = RulesPredictor.for_model(model)
        entry = raw.get(model) or {}
        current, previous = entry.get("current"), entry.get("previous")
        slot = ModelSlot(
            model=model, rules=rules, primary=rules, registry_current=current, registry_previous=previous
        )
        if current:
            try:
                slot.primary = load_predictor(model, current, version_folder(settings, model, current))
            except ModelLoadError as exc:
                slot.load_error = str(exc)
                log.warning("model_load_failed %s; serving %s", exc, rules.model_version)
        reg.slots[model] = slot
    return reg
