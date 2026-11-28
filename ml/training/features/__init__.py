"""Feature builders (Doc 1 §3 key features). Shared by training and ml/serving: contract item -> feature row.

    from ml.training.features import SPECS, rows_for
    X = rows_for("crowd", items, encoders)        # list of feature rows, same order as items

build.py writes the training tables to 02_features/<model>_features_<date>.parquet (+ feature_list.json).
"""

from __future__ import annotations

from typing import Any

from ml.training.features.specs import SPECS, Encoders, FeatureSpec, ranker_rows

__all__ = ["SPECS", "Encoders", "FeatureSpec", "feature_list", "rows_for"]


def feature_list(model: str) -> list[str]:
    return list(SPECS[model].features)


def rows_for(model: str, items: list[dict[str, Any]], encoders: Encoders) -> list[list[float]]:
    """One feature row per item (ranker: one row per candidate, items in order)."""
    if model == "ranker":
        return [row for item in items for row in ranker_rows(item, encoders)]
    fn = SPECS[model].row
    assert fn is not None
    return [fn(item, encoders) for item in items]
