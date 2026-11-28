"""Last-mile model (Doc 1 Model 5): LightGBM wait quantiles (p50, p90) + availability classifier.

    python -m ml.training.train_lastmile [--version v0.2.0] [--n-sim 20000]

Label: D11 field survey waits and got_ride (clean_lastmile_survey.py); simulated while the survey is thin.
Metrics: MAE on wait, p90 coverage, calibration of availability_prob (reliability table, ECE, Brier).
"""

from __future__ import annotations

import argparse
from pathlib import Path

from ml.training import plots
from ml.training.common import evaluate_saved, fit, importance, prepare, save_model
from ml.training.paths import LOGS


def train(
    version: str = "v0.2.0",
    n_sim: int | None = None,
    out_root: Path | None = None,
    features_dir: Path | None = None,
    write_features: bool = True,
    make_plots: bool = True,
) -> Path:
    prep = prepare("lastmile", n_sim, write_features, features_dir)
    tr, va = prep.part("train"), prep.part("valid")
    xt, xv, cat = prep.x("train"), prep.x("valid"), prep.categorical
    boosters = {
        "p50": fit(
            {"objective": "quantile", "alpha": 0.5, "metric": "quantile"},
            xt,
            tr["wait_min"],
            xv,
            va["wait_min"],
            cat,
        ),
        "p90": fit(
            {"objective": "quantile", "alpha": 0.9, "metric": "quantile"},
            xt,
            tr["wait_min"],
            xv,
            va["wait_min"],
            cat,
        ),
        "availability": fit(
            {"objective": "binary", "metric": "binary_logloss"},
            xt,
            tr["got_ride"].astype(int),
            xv,
            va["got_ride"].astype(int),
            cat,
        ),
    }
    folder = save_model(
        prep,
        version,
        boosters,
        {},
        algorithm="LightGBM quantile regression (wait p50, p90) + LightGBM binary classifier (availability)",
        notes="wait_p90 >= 1.2 x wait_p50; availability_prob clipped to 0.02-0.98.",
        out_root=out_root,
    )
    m = evaluate_saved(prep, folder, {"feature_importance_gain": importance(boosters["p50"], prep.features)})
    if make_plots:
        plots.calibration(
            m["calibration"],
            f"lastmile {folder.name}: availability calibration (test)",
            [folder / "calibration.png", LOGS / "training" / f"lastmile_{folder.name}_calibration.png"],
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
