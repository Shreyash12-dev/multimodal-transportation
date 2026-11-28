"""Crowd model (Doc 1 Model 1): LightGBM classifier (Low / Medium / High) + LightGBM regressor (load_pct).

    python -m ml.training.train_crowd [--version v0.2.0] [--n-sim 30000]

Label: crowd-feedback taps (Empty / Seats -> Low, Standing -> Medium, Packed -> High;
clean_crowd_feedback.py);
load_pct for real taps is the level's midpoint (taps carry no %). Simulated data when feedback is thin.
Metrics: accuracy, macro F1, confusion matrix, MAE on load_pct. Saved as crowd/<version>/model.txt
(classifier)
+ model_load_pct.txt.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from ml.training import plots
from ml.training.common import evaluate_saved, fit, importance, prepare, save_model
from ml.training.paths import LOGS

CLASSES = ("Low", "Medium", "High")


def train(
    version: str = "v0.2.0",
    n_sim: int | None = None,
    out_root: Path | None = None,
    features_dir: Path | None = None,
    write_features: bool = True,
    make_plots: bool = True,
) -> Path:
    prep = prepare("crowd", n_sim, write_features, features_dir)
    tr, va = prep.part("train"), prep.part("valid")
    cls = {c: i for i, c in enumerate(CLASSES)}
    clf = fit(
        {"objective": "multiclass", "num_class": 3, "metric": "multi_logloss"},
        prep.x("train"),
        tr["crowd_level"].map(cls),
        prep.x("valid"),
        va["crowd_level"].map(cls),
        prep.categorical,
    )
    reg = fit(
        {"objective": "regression", "metric": "l1"},
        prep.x("train"),
        tr["load_pct"],
        prep.x("valid"),
        va["load_pct"],
        prep.categorical,
    )
    folder = save_model(
        prep,
        version,
        {"classifier": clf, "load_pct": reg},
        {},
        algorithm="LightGBM multiclass classifier (Low/Medium/High) + LightGBM regressor (load_pct)",
        notes="crowd_level from the classifier; load_pct from the regressor kept inside the level's band; "
        "seat_chance from load_pct with the stub's curve.",
        out_root=out_root,
        extra_meta={"classes": list(CLASSES)},
    )
    m = evaluate_saved(
        prep,
        folder,
        {
            "feature_importance_gain": importance(clf, prep.features),
            "best_iteration": {"classifier": clf.best_iteration, "load_pct": reg.best_iteration},
        },
    )
    if make_plots:
        _plots(m, folder)
    return folder


def _plots(m: dict[str, Any], folder: Path) -> None:
    tag = folder.name
    plots.confusion(
        m["confusion_matrix"]["rows_true_cols_pred"],
        list(CLASSES),
        f"crowd {tag}: confusion (test)",
        [folder / "confusion.png", LOGS / "training" / f"crowd_{tag}_confusion.png"],
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", default="v0.2.0")
    ap.add_argument("--n-sim", type=int)
    args = ap.parse_args(argv)
    print(train(args.version, args.n_sim))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
