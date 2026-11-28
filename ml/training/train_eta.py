"""Road ETA correction (Doc 1 Model 3): LightGBM on the ratio actual / API ETA (quantiles 0.5 and 0.9).

    python -m ml.training.train_eta [--version v0.2.0] [--n-sim 20000]

Label: real trip durations vs the API estimate (clean_traffic.py sample trips); simulated while thin. When the
API had no answer (api_eta_min = 0) the base is distance at the stub's fallback speed.
Metrics: MAE, MAPE, p90 coverage.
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
    prep = prepare("eta", n_sim, write_features, features_dir)
    tr, va = prep.part("train"), prep.part("valid")
    boosters = {
        f"p{int(a * 100)}": fit(
            {"objective": "quantile", "alpha": a, "metric": "quantile"},
            prep.x("train"),
            tr["ratio"],
            prep.x("valid"),
            va["ratio"],
            prep.categorical,
        )
        for a in (0.5, 0.9)
    }
    folder = save_model(
        prep,
        version,
        boosters,
        {},
        algorithm="LightGBM quantile regression on actual / API ETA (alpha 0.5 and 0.9)",
        notes="eta = base x ratio; base = api_eta_min or distance at the stub's fallback speed.",
        out_root=out_root,
    )
    evaluate_saved(prep, folder, {"feature_importance_gain": importance(boosters["p50"], prep.features)})
    if make_plots:
        from ml.serving.models import load_predictor

        items, labels = test_split(prep)
        out = predict_batched(load_predictor("eta", folder.name, folder), items[:2000])
        plots.scatter(
            [lb["actual_min"] for lb in labels[:2000]],
            [o["eta_p50_min"] for o in out],
            f"eta {folder.name}: p50 vs actual (test)",
            "actual min",
            "predicted p50 min",
            [folder / "p50_vs_actual.png", LOGS / "training" / f"eta_{folder.name}_scatter.png"],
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
