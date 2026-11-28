"""Personalisation ranker (Doc 1 Model 6): LightGBM LambdaRank on route_choices.

    python -m ml.training.train_ranker [--version v0.2.0] [--n-sim 8000]

Doc 1: "Do not start this until you have real usage data. Until then it returns the same order as the weighted
formula." So this trains on SIMULATED choices only to keep the pipeline ready; the rank stub stays live
(rank is not in registry.json, and approve_model.py refuses a simulated ranker for production). The D16
export (hour, weekday, chosen journey, rank, weights) also lacks the other candidates' numbers, so a real
training set needs candidate lists logged first (PROGRESS.md "Needs from user").
Metrics: top-1 (the chosen journey ranked first), MRR, NDCG@3.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from ml.training.common import evaluate_saved, fit, importance, prepare, save_model


def train(
    version: str = "v0.2.0",
    n_sim: int | None = None,
    out_root: Path | None = None,
    features_dir: Path | None = None,
    write_features: bool = True,
    make_plots: bool = True,
) -> Path:
    prep = prepare("ranker", n_sim, write_features, features_dir)
    tr, va = prep.part("train"), prep.part("valid")
    groups_tr = tr.groupby("group", sort=False).size().to_numpy()
    groups_va = va.groupby("group", sort=False).size().to_numpy()
    rk = fit(
        {"objective": "lambdarank", "metric": "ndcg", "eval_at": [1, 3], "min_data_in_leaf": 20},
        prep.x("train"),
        tr["relevance"],
        prep.x("valid"),
        va["relevance"],
        prep.categorical,
        group_train=groups_tr,
        group_valid=groups_va,
    )
    folder = save_model(
        prep,
        version,
        {"main": rk},
        {},
        algorithm="LightGBM LambdaRank (relevance 1 = the chosen journey)",
        notes="Simulated until real route_choices with candidate lists exist; the rank stub stays live.",
        out_root=out_root,
    )
    evaluate_saved(prep, folder, {"feature_importance_gain": importance(rk, prep.features)})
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
