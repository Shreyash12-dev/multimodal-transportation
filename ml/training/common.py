"""Shared training helpers: feature tables, LightGBM fitting, and the Doc 1 §7 save format.

A trained version folder 03_models/<model>/vX.Y.Z[-sim]/ holds:
    model.txt (+ model_<name>.txt)   LightGBM boosters (never committed to Git, CLAUDE.md rule 12)
    metadata.json                    model_name, version, model_version, kind, algorithm, trained_on,
                                     train_date, is_simulated, model_files, notes ...
    metrics.json                     test-split metrics
    feature_list.json                feature names in column order (= ml.training.features.SPECS)
    encoders.json                    lookups the feature builder needs at serving time
    input_schema.json / output_schema.json   copies of contracts/models/<model>.{input,output}.json
    test_cases.jsonl                 1,000 held-out contract items + labels (compare.py, Backend §10.4 step 3)
Versions trained on simulated data get the suffix -sim (model_version e.g. crowd-v0.2.0-sim).
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd

from ml.training.features import SPECS, Encoders
from ml.training.features.build import build
from ml.training.paths import CONTRACTS, MODEL_DIRS, MODELS, REGISTRY_KEY

SEED = 7
N_TEST_CASES = 1000
BASE_PARAMS: dict[str, Any] = {
    "learning_rate": 0.05,
    "num_leaves": 31,
    "min_data_in_leaf": 40,
    "feature_fraction": 0.9,
    "bagging_fraction": 0.9,
    "bagging_freq": 1,
    "lambda_l2": 1.0,
    "seed": SEED,
    "deterministic": True,
    "num_threads": 4,
    "verbose": -1,
}


class Prepared:
    """Feature table + encoders + dataset info for one model, split into train / valid / test."""

    def __init__(self, model: str, table: pd.DataFrame, encoders: Encoders, info: dict[str, Any]) -> None:
        self.model = model
        self.table = table
        self.encoders = encoders
        self.info = info
        self.features = list(SPECS[model].features)
        self.categorical = SPECS[model].categorical_index

    def part(self, split: str) -> pd.DataFrame:
        return self.table[self.table["split"] == split]

    def x(self, split: str) -> np.ndarray:
        x: np.ndarray = self.part(split)[self.features].to_numpy(dtype=float)
        return x

    @property
    def is_simulated(self) -> bool:
        return bool(self.info["is_simulated"])


def prepare(
    model: str, n_sim: int | None = None, write_features: bool = True, features_dir: Path | None = None
) -> Prepared:
    table, encoders, info = build(model, out_dir=features_dir, n_sim=n_sim, write=write_features)
    return Prepared(model, table, encoders, info)


def fit(
    params: dict[str, Any],
    x_train: np.ndarray,
    y_train: Any,
    x_valid: np.ndarray,
    y_valid: Any,
    categorical: list[int],
    rounds: int = 600,
    group_train: Any = None,
    group_valid: Any = None,
) -> lgb.Booster:
    train = lgb.Dataset(
        x_train,
        label=y_train,
        categorical_feature=categorical or "auto",
        group=group_train,
        free_raw_data=False,
    )
    valid = lgb.Dataset(
        x_valid, label=y_valid, categorical_feature=categorical or "auto", group=group_valid, reference=train
    )
    return lgb.train(
        {**BASE_PARAMS, **params},
        train,
        num_boost_round=rounds,
        valid_sets=[valid],
        callbacks=[lgb.early_stopping(40, verbose=False)],
    )


def version_name(base: str, is_simulated: bool) -> str:
    return f"{base}-sim" if is_simulated else base


def save_model(
    prep: Prepared,
    version_base: str,
    boosters: dict[str, lgb.Booster],
    metrics: dict[str, Any],
    algorithm: str,
    notes: str,
    out_root: Path | None = None,
    extra_meta: dict[str, Any] | None = None,
) -> Path:
    """Write the version folder (Doc 1 §7 "Save a trained model") and return it."""
    key = REGISTRY_KEY.get(prep.model, prep.model)  # registry / contract name (ranker -> rank)
    version = version_name(version_base, prep.is_simulated)
    folder = (out_root or MODELS) / MODEL_DIRS.get(key, key) / version
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    files = {}
    for i, (name, booster) in enumerate(boosters.items()):
        file = "model.txt" if i == 0 else f"model_{name}.txt"
        booster.save_model(str(folder / file))
        files[name] = file
    meta = {
        "model_name": key,
        "version": version,
        "model_version": f"{key}-{version}",
        "kind": "lightgbm",
        "algorithm": algorithm,
        "trained_on": prep.info.get("features_file") or prep.info.get("source"),
        "data_source": prep.info.get("source"),
        "train_date": str(dt.date.today()),
        "is_simulated": prep.is_simulated,
        "rows": {s: int((prep.table["split"] == s).sum()) for s in ("train", "valid", "test")},
        "model_files": files,
        "lightgbm_version": lgb.__version__,
        "notes": notes,
        **(extra_meta or {}),
    }
    if prep.is_simulated:
        meta["warning"] = (
            "Trained on SIMULATED data (is_simulated=true): proves the pipeline only. Never present "
            "it as accurate; approve_model.py allows it for staging, never production."
        )
    _dump(folder / "metadata.json", meta)
    _dump(folder / "metrics.json", metrics)
    _dump(folder / "feature_list.json", prep.features)
    encoders = {k: v for k, v in prep.encoders.items() if not k.startswith("_")}  # no run-time caches
    (folder / "encoders.json").write_text(json.dumps(encoders), encoding="utf-8")
    for direction in ("input", "output"):
        shutil.copyfile(CONTRACTS / f"{key}.{direction}.json", folder / f"{direction}_schema.json")
    write_test_cases(prep, folder / "test_cases.jsonl")
    return folder


def write_test_cases(prep: Prepared, path: Path) -> None:
    """The first 1,000 test-split cases: contract item + labels, one JSON per line."""
    from ml.training.datasets import LABELS

    test = prep.part("test")
    if prep.model == "ranker":
        groups = test.groupby("group", sort=True)
        lines = []
        for _, g in list(groups)[:N_TEST_CASES]:
            lines.append(
                {
                    "item": json.loads(g["item"].iloc[0]),
                    "labels": {"chosen_index": int(np.argmax(g["relevance"]))},
                }
            )
    else:
        lines = [
            {"item": json.loads(r["item"]), "labels": {k: _plain(r[k]) for k in LABELS[prep.model]}}
            for _, r in test.head(N_TEST_CASES).iterrows()
        ]
    path.write_text("".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8")


def read_test_cases(folder: Path) -> list[dict[str, Any]]:
    path = folder / "test_cases.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _plain(v: Any) -> Any:
    if isinstance(v, np.generic):
        return v.item()
    return v


def _dump(path: Path, obj: Any) -> None:
    path.write_text(
        json.dumps(obj, indent=2, ensure_ascii=False, default=_plain) + "\n", encoding="utf-8", newline="\n"
    )


def test_split(prep: Prepared) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """All test-split contract items and their labels (ranker: one item per candidate list)."""
    from ml.training.datasets import LABELS

    test = prep.part("test")
    if prep.model == "ranker":
        items, labels = [], []
        for _, g in test.groupby("group", sort=True):
            items.append(json.loads(g["item"].iloc[0]))
            labels.append({"chosen_index": int(np.argmax(g["relevance"].to_numpy()))})
        return items, labels
    items = [json.loads(s) for s in test["item"]]
    labels = [
        {k: _plain(v) for k, v in zip(LABELS[prep.model], vals, strict=True)}
        for vals in test[LABELS[prep.model]].itertuples(index=False)
    ]
    return items, labels


def predict_batched(predictor: Any, items: list[dict[str, Any]], batch: int = 500) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i in range(0, len(items), batch):
        out.extend(predictor.predict(items[i : i + batch]))
    return out


def evaluate_saved(prep: Prepared, folder: Path, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Load the saved folder through ml-serving's loader (the exact serving path), score the whole test
    split and write metrics.json. Returns the metrics."""
    from ml.serving.models import load_predictor
    from ml.training.evaluate import score

    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    predictor = load_predictor(meta["model_name"], meta["version"], folder)
    items, labels = test_split(prep)
    outputs = predict_batched(predictor, items)
    metrics = {
        "split": "test",
        "is_simulated": prep.is_simulated,
        **score(meta["model_name"], outputs, labels, items),
        **(extra or {}),
    }
    if prep.is_simulated:
        metrics["note"] = "Measured on SIMULATED data: shows the pipeline works, not real-world accuracy."
    _dump(folder / "metrics.json", metrics)
    return metrics


def importance(booster: lgb.Booster, features: list[str]) -> dict[str, float]:
    gain = booster.feature_importance(importance_type="gain")
    total = float(gain.sum()) or 1.0
    return {
        f: round(float(g) / total, 4)
        for f, g in sorted(zip(features, gain, strict=True), key=lambda t: -t[1])
    }


def save_plot(fig: Any, *paths: Path) -> None:
    for p in paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(p, dpi=110, bbox_inches="tight")
