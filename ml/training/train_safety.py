"""Safety model (Doc 1 Model 4): gradient boosting (LightGBM) on OSM feature aggregates vs safety labels.

    python -m ml.training.train_safety [--version v0.2.0] [--n-sim 20000]

Labels: survey ratings when they exist, else the documented OSM proxy (build_safety_labels.py, assumptions
A1-A7
in 00_docs/safety_label_assumptions.md) -> is_simulated = true. Always an estimate in the app.
Metrics: correlation with the labels (Pearson, Spearman), rank agreement (Kendall tau), MAE. With real expert
rankings (raw/safety/expert_ranking_*.csv) the rank agreement should be measured against those instead.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from ml.training import plots
from ml.training.common import (
    evaluate_saved,
    fit,
    importance,
    predict_batched,
    prepare,
    save_model,
    test_split,
)
from ml.training.paths import LOGS


def train(
    version: str = "v0.2.0",
    n_sim: int | None = None,
    out_root: Path | None = None,
    features_dir: Path | None = None,
    write_features: bool = True,
    make_plots: bool = True,
) -> Path:
    prep = prepare("safety", n_sim, write_features, features_dir)
    tr, va = prep.part("train"), prep.part("valid")
    reg = fit(
        {"objective": "regression", "metric": "l2"},
        prep.x("train"),
        tr["safety_label"],
        prep.x("valid"),
        va["safety_label"],
        prep.categorical,
    )
    folder = save_model(
        prep,
        version,
        {"main": reg},
        {},
        algorithm="LightGBM gradient boosting regressor on OSM 3x3-cell aggregates + hour / night",
        notes="Labels are the OSM proxy unless survey ratings exist; see "
        "00_docs/safety_label_assumptions.md. "
        "Factors are the proxy's components so users see why.",
        out_root=out_root,
        extra_meta={"label_assumptions": "00_docs/safety_label_assumptions.md"},
    )
    evaluate_saved(prep, folder, {"feature_importance_gain": importance(reg, prep.features)})
    if make_plots:
        from ml.serving.models import load_predictor

        items, labels = test_split(prep)
        out = predict_batched(load_predictor("safety", folder.name, folder), items[:2000])
        plots.scatter(
            [lb["safety_label"] for lb in labels[:2000]],
            [o["safety_score"] for o in out],
            f"safety {folder.name}: score vs label (test)",
            "label",
            "predicted",
            [folder / "score_vs_label.png", LOGS / "training" / f"safety_{folder.name}_scatter.png"],
        )
    return folder


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", default="v0.2.0")
    ap.add_argument("--n-sim", type=int)
    args = ap.parse_args(argv)
    print(train(args.version, args.n_sim))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
