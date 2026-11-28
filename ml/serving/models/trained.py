"""Trained LightGBM versions behind /predict/* (Doc 1 §4): the folder's boosters + encoders, features built
inside the endpoint from the contract input with the training code (ml.training.features), outputs in
contract shape.

metadata.json of a trained folder:
    {"kind": "lightgbm", "model_version": "crowd-v0.2.0-sim", "model_files": {"classifier": "model.txt",
     "load_pct": "model_load_pct.txt"}, "is_simulated": true, ...}

Output rules per model (documented in each training script too):
- crowd: crowd_level = the classifier's most likely level, confidence = its probability; load_pct = the
  regressor, kept inside the chosen level's band (Low < 45 <= Medium < 80 <= High) so level and crowd_score
  never contradict; seat_chance from load_pct with the stub's curve (taps carry no seat label).
- delay: p50 / p90 quantile boosters (p90 >= p50 + 0.5, p50 >= 0); p_on_time = P(delay < slack_min) from a
  lognormal through the two quantiles (the stub's p_within), clipped to 0.02-0.98.
- eta: base ETA (API, or distance at the stub's speed) x the predicted ratio quantiles.
- lastmile: wait p50 / p90 quantile boosters, availability_prob = classifier probability (0.02-0.98).
- safety: score = regressor; factors from the OSM aggregates (same formulas as the labels).
- rank: LambdaRank scores per candidate, best first; ties keep the input order.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Final

from app.stubs._common import clip, parse_time
from app.stubs.crowd_stub import LOW_MAX, MEDIUM_MAX, seat_chance_for
from app.stubs.delay_stub import p_within
from app.utils.sunset import is_night
from ml.training.features import SPECS, rows_for
from ml.training.features.safety_factors import DEFAULT_REPORTS, factors
from ml.training.features.specs import eta_base_min, safety_aggregate

CROWD_CLASSES: Final = ("Low", "Medium", "High")
# whole percentages inside each level's band (stub thresholds), so rounding never crosses a level
LEVEL_BANDS: Final = {
    "Low": (0.0, LOW_MAX - 1),
    "Medium": (LOW_MAX, MEDIUM_MAX - 1),
    "High": (MEDIUM_MAX, 100.0),
}
SPEC_OF: Final = {"rank": "ranker"}


class TrainedLoadError(RuntimeError):
    pass


class LightGBMPredictor:
    kind = "lightgbm"

    def __init__(self, model: str, folder: Path, meta: dict[str, Any]) -> None:
        try:
            import lightgbm as lgb
            import numpy as np
        except ImportError as exc:  # serving image without the ML runtime: rules keep answering
            raise TrainedLoadError(f"lightgbm not installed: {exc}") from exc
        self._np = np
        self.model = model
        self.model_version = str(meta["model_version"])
        self.is_simulated = bool(meta.get("is_simulated"))
        self.spec = SPECS[SPEC_OF.get(model, model)]
        features = json.loads((folder / "feature_list.json").read_text(encoding="utf-8"))
        if list(features) != list(self.spec.features):
            raise TrainedLoadError(f"{model}: feature_list.json does not match the feature builder")
        files: dict[str, str] = meta.get("model_files") or {"main": "model.txt"}
        self.boosters = {}
        for name, file in files.items():
            path = folder / file
            if not path.exists():
                raise TrainedLoadError(f"{model}: model file {file} missing in {folder}")
            try:
                self.boosters[name] = lgb.Booster(model_file=str(path))
            except Exception as exc:  # corrupt / not a LightGBM model
                raise TrainedLoadError(f"{model}: cannot load {file}: {exc}") from exc
        enc = folder / "encoders.json"
        self.encoders: dict[str, Any] = json.loads(enc.read_text(encoding="utf-8")) if enc.exists() else {}

    # ------------------------------------------------------------ helpers
    def _matrix(self, items: list[dict[str, Any]]) -> Any:
        rows = rows_for(self.spec.model, items, self.encoders)
        return self._np.asarray(rows, dtype=float).reshape(len(rows), len(self.spec.features))

    def _run(self, name: str, x: Any) -> Any:
        return self.boosters[name].predict(x, num_threads=1)

    # ------------------------------------------------------------ predict
    def predict(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not items:
            return []
        fn = getattr(self, f"_predict_{self.spec.model}")
        out: list[dict[str, Any]] = fn(items)
        return out

    def _predict_crowd(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        x = self._matrix(items)
        proba = self._run("classifier", x)
        load = self._run("load_pct", x)
        out = []
        for p, raw_load in zip(proba, load, strict=True):
            k = int(self._np.argmax(p))
            level = CROWD_CLASSES[k]
            lo, hi = LEVEL_BANDS[level]
            load_pct = round(clip(float(raw_load), lo, hi))
            out.append(
                {
                    "crowd_level": level,
                    "load_pct": load_pct,
                    "seat_chance": seat_chance_for(load_pct),
                    "confidence": round(float(p[k]), 2),
                    "model_version": self.model_version,
                }
            )
        return out

    def _predict_delay(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        x = self._matrix(items)
        q50, q90 = self._run("p50", x), self._run("p90", x)
        out = []
        for item, a, b in zip(items, q50, q90, strict=True):
            p50 = max(0.0, float(a))
            p90 = max(float(b), p50 + 0.5)
            p50, p90 = round(p50, 1), round(p90, 1)
            out.append(
                {
                    "delay_p50_min": p50,
                    "delay_p90_min": p90,
                    "p_on_time": round(p_within(float(item.get("slack_min") or 0.0), p50, p90), 2),
                    "model_version": self.model_version,
                }
            )
        return out

    def _predict_eta(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        x = self._matrix(items)
        r50, r90 = self._run("p50", x), self._run("p90", x)
        out = []
        for item, a, b in zip(items, r50, r90, strict=True):
            base = eta_base_min(item)
            p50 = max(0.0, base * clip(float(a), 0.5, 3.0))
            p90 = max(base * clip(float(b), 0.5, 4.0), p50 * 1.05)
            out.append(
                {
                    "eta_p50_min": round(p50, 1),
                    "eta_p90_min": round(p90, 1),
                    "model_version": self.model_version,
                }
            )
        return out

    def _predict_lastmile(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        x = self._matrix(items)
        w50, w90, avail = self._run("p50", x), self._run("p90", x), self._run("availability", x)
        out = []
        for a, b, p in zip(w50, w90, avail, strict=True):
            p50 = max(0.5, float(a))
            p90 = max(float(b), p50 * 1.2)
            out.append(
                {
                    "wait_p50_min": round(p50, 1),
                    "wait_p90_min": round(p90, 1),
                    "availability_prob": round(clip(float(p), 0.02, 0.98), 2),
                    "model_version": self.model_version,
                }
            )
        return out

    def _predict_safety(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        x = self._matrix(items)
        score = self._run("main", x)
        out = []
        for item, s in zip(items, score, strict=True):
            agg = safety_aggregate(item, self.encoders)
            if all(math.isnan(v) for v in agg):  # unknown stop / empty polyline: neutral factors
                f = {k: DEFAULT_REPORTS for k in ("lighting", "activity", "police_distance", "user_reports")}
            else:
                f = factors(agg, is_night(item["city"], parse_time(item["time"])))
            out.append(
                {
                    "safety_score": round(clip(float(s), 0.0, 1.0), 2),
                    "factors": {k: round(clip(v, 0.0, 1.0), 2) for k, v in f.items()},
                    "model_version": self.model_version,
                }
            )
        return out

    def _predict_ranker(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        x = self._matrix(items)
        scores = self._run("main", x) if len(x) else []
        out, k = [], 0
        for item in items:
            cands = item.get("candidates") or []
            s = [float(v) for v in scores[k : k + len(cands)]]
            k += len(cands)
            order = sorted(range(len(cands)), key=lambda i: -s[i])
            out.append(
                {
                    "ranked": [
                        {"journey_id": cands[i]["journey_id"], "personal_score": round(s[i], 4)}
                        for i in order
                    ],
                    "model_version": self.model_version,
                }
            )
        return out
