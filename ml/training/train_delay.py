"""Delay model (Doc 1 Model 2): LightGBM quantile regression p50 + p90; p_on_time from the two quantiles.

    python -m ml.training.train_delay [--version v0.2.0] [--n-sim 30000]

Label: actual - scheduled arrival at the leg's to_stop (clean_live_feed.py); simulated while the live feed is
thin. p_on_time = P(delay < slack_min) from a lognormal through p50 and p90 (the stub's p_within).
Metrics: MAE, pinball loss (p50, p90), p90 coverage, and calibration of p_on_time (reliability table, ECE,
Brier:
"does 80 % mean about 80 % on time?"). `calibrated` is true only when ECE <= 0.05 on REAL data; only then may
the backend set CALIBRATED_P_ON_TIME=true (Backend Guide §10.4).
"""

from __future__ import annotations

import argparse
from pathlib import Path

from ml.training import plots
from ml.training.common import evaluate_saved, fit, importance, prepare, save_model
from ml.training.paths import LOGS

ECE_MAX = 0.05


def train(
    version: str = "v0.2.0",
    n_sim: int | None = None,
    out_root: Path | None = None,
    features_dir: Path | None = None,
    write_features: bool = True,
    make_plots: bool = True,
) -> Path:
    prep = prepare("delay", n_sim, write_features, features_dir)
    tr, va = prep.part("train"), prep.part("valid")
    boosters = {
        f"p{int(a * 100)}": fit(
            {"objective": "quantile", "alpha": a, "metric": "quantile"},
            prep.x("train"),
            tr["delay_min"],
            prep.x("valid"),
            va["delay_min"],
            prep.categorical,
        )
        for a in (0.5, 0.9)
    }
    folder = save_model(
        prep,
        version,
        boosters,
        {},
        algorithm="LightGBM quantile regression (alpha 0.5 and 0.9); p_on_time from the quantiles",
        notes="p50 >= 0, p90 >= p50 + 0.5; p_on_time = lognormal P(delay < slack) through p50/p90.",
        out_root=out_root,
    )
    m = evaluate_saved(prep, folder, {"feature_importance_gain": importance(boosters["p50"], prep.features)})
    m["calibrated"] = bool(m["p_on_time_ece"] <= ECE_MAX and not prep.is_simulated)
    m["calibration_rule"] = f"ECE <= {ECE_MAX} on real data; simulated data never counts as calibrated"
    from ml.training.common import _dump

    _dump(folder / "metrics.json", m)
    if make_plots:
        plots.calibration(
            m["calibration"],
            f"delay {folder.name}: p_on_time calibration (test)",
            [folder / "calibration.png", LOGS / "training" / f"delay_{folder.name}_calibration.png"],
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
