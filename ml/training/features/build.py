"""Feature tables per model (Doc 1 §7: 02_features/ feature tables per model, parquet).

    python -m ml.training.features.build [--model crowd ...]
        -> 02_features/<model>_features_<date>.parquet   (features + labels + split, item, is_simulated)
        -> 02_features/<model>_feature_list.json         (the Doc 1 key features, in column order)
        -> 02_features/<model>_encoders_<date>.json       (lookups fitted on the train split)

Splits: simulated data -> seeded random; real data -> by time (the last 20 % is test, so the model is
judged on the future). The test split always keeps at least 1,000 cases for compare.py (Doc 1 §4 rule 3).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ml.training import lookups
from ml.training.datasets import LABELS, load_dataset
from ml.training.features import SPECS, Encoders, feature_list, rows_for
from ml.training.paths import FEATURES, today

TEST_MIN = 1200
VALID_FRAC = 0.1


def fit_encoders(model: str, df: pd.DataFrame) -> Encoders:
    """Lookups the row builders need, fitted on the training rows only."""
    if model == "crowd":
        return {"stop_types": lookups.stop_types()}
    if model == "delay":
        train = df[df["split"] == "train"] if "split" in df else df
        items = [json.loads(s) for s in train["item"]]
        routes = pd.Series([i["route_id"] for i in items], index=train.index)
        modes = pd.Series([i["mode"] for i in items], index=train.index)
        st = lookups.stops()
        return {
            "routes": sorted(routes.unique().tolist()),
            "stops": {r.stop_id: [round(r.lat, 6), round(r.lon, 6)] for r in st.itertuples()},
            "route_delay_p50": {
                k: round(float(v), 2) for k, v in train["delay_min"].groupby(routes).median().items()
            },
            "mode_delay_p50": {
                k: round(float(v), 2) for k, v in train["delay_min"].groupby(modes).median().items()
            },
        }
    if model == "lastmile":
        return {"area_types": lookups.area_types()}
    if model == "safety":
        st = lookups.stops()
        return {
            "cells": lookups.neighbourhood_cells(),
            "police": lookups.police_points(),
            "stops": {r.stop_id: [round(r.lat, 6), round(r.lon, 6)] for r in st.itertuples()},
        }
    return {}


def assign_split(df: pd.DataFrame, is_simulated: bool, seed: int = 7) -> pd.Series:
    n = len(df)
    n_test = max(TEST_MIN, int(0.2 * n)) if n > TEST_MIN * 2 else max(1, int(0.3 * n))
    n_valid = max(1, int(VALID_FRAC * n))
    if is_simulated:
        order = np.random.default_rng(seed).permutation(n)
    else:  # by time: the newest rows are the test set
        times = [
            json.loads(s).get("departure_time")
            or json.loads(s).get("time")
            or json.loads(s).get("scheduled_departure")
            or ""
            for s in df["item"]
        ]
        order = np.argsort(np.array(times, dtype=str), kind="stable")[::-1]
    split = np.full(n, "train", dtype=object)
    split[order[:n_test]] = "test"
    split[order[n_test : n_test + n_valid]] = "valid"
    return pd.Series(split, index=df.index)


def build_table(model: str, df: pd.DataFrame, encoders: Encoders) -> pd.DataFrame:
    """Feature columns (+ labels, split, item, is_simulated). Ranker: one row per candidate with `group` and
    `relevance` (1 = the journey the user chose)."""
    items = [json.loads(s) for s in df["item"]]
    names = feature_list(model)
    if model == "ranker":
        rows, groups, rel, split, sim, raw = [], [], [], [], [], []
        for gi, (item, chosen) in enumerate(zip(items, df["chosen_index"], strict=True)):
            r = rows_for(model, [item], encoders)
            rows.extend(r)
            groups.extend([gi] * len(r))
            rel.extend([1 if k == chosen else 0 for k in range(len(r))])
            split.extend([df["split"].iloc[gi]] * len(r))
            sim.extend([bool(df["is_simulated"].iloc[gi])] * len(r))
            raw.extend([df["item"].iloc[gi]] * len(r))
        out = pd.DataFrame(rows, columns=names)
        out["group"], out["relevance"], out["split"], out["is_simulated"], out["item"] = (
            groups,
            rel,
            split,
            sim,
            raw,
        )
        return out
    out = pd.DataFrame(rows_for(model, items, encoders), columns=names, index=df.index)
    for col in [*LABELS[model], "split", "is_simulated", "item"]:
        out[col] = df[col]
    return out


def build(
    model: str, out_dir: Path | None = None, n_sim: int | None = None, seed: int = 7, write: bool = True
) -> tuple[pd.DataFrame, Encoders, dict[str, Any]]:
    df, info = load_dataset(model, n_sim=n_sim, seed=seed)
    df = df.reset_index(drop=True)
    df["split"] = assign_split(df, info["is_simulated"], seed)
    encoders = fit_encoders(model, df)
    table = build_table(model, df, encoders)
    info = {**info, "rows": len(df), "date": today(), "categorical": list(SPECS[model].categorical)}
    if write:
        out = out_dir or FEATURES
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"{model}_features_{today()}.parquet"
        table.to_parquet(path, index=False)
        (out / f"{model}_feature_list.json").write_text(
            json.dumps(feature_list(model), indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        (out / f"{model}_encoders_{today()}.json").write_text(json.dumps(encoders), encoding="utf-8")
        info["features_file"] = path.name
    return table, encoders, info


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=sorted(SPECS), action="append")
    ap.add_argument("--n-sim", type=int)
    args = ap.parse_args(argv)
    for model in args.model or sorted(SPECS):
        table, _, info = build(model, n_sim=args.n_sim)
        sim = "SIMULATED" if info["is_simulated"] else "real"
        print(f"{model}: {len(table)} rows ({sim}) -> {info.get('features_file')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
