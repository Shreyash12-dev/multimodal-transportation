"""Safety factors from OSM neighbourhood aggregates (SAFETY_AGG order), shared by the label builder and the
trained safety model's output (the contract's `factors`, shown to users so they see why).

ASSUMPTION (documented in 00_docs/safety_label_assumptions.md): there is no standard safety label, so the
proxy is an expert-weighted index of OSM features: more street lamps / lit ways, more shops and hospitals
(people around), a police station nearby and footpaths make a place safer; after sunset only 24 h shops and
hospitals count as activity and lighting weighs most. user_reports stays neutral (0.6) until real reports
exist.
"""

from __future__ import annotations

import math
from typing import Final

DEFAULT_REPORTS: Final = 0.6
DAY_WEIGHTS: Final = {"lighting": 0.15, "activity": 0.40, "police_distance": 0.30, "footpath": 0.15}
NIGHT_WEIGHTS: Final = {"lighting": 0.40, "activity": 0.25, "police_distance": 0.25, "footpath": 0.10}
NIGHT_MULTIPLIER: Final = 0.9


def _sat(x: float, scale: float) -> float:
    return 1.0 - math.exp(-max(0.0, x) / scale)


def factors(agg: list[float], night: bool) -> dict[str, float]:
    """lighting, activity, police_distance (1 = close), footpath, user_reports, each 0-1 (1 = safest)."""
    lamp, lit, _police, hospital, clinic, shop, shop24, footway, police_km = (
        0.0 if math.isnan(v) else v for v in agg
    )
    if math.isnan(agg[8]):
        police_km = 5.0
    activity = _sat(3 * shop24 + 2 * hospital, 4.0) if night else _sat(shop + 2 * hospital + clinic, 8.0)
    return {
        "lighting": _sat(lamp + 2 * lit, 6.0),
        "activity": activity,
        "police_distance": math.exp(-police_km / 2.0),
        "footpath": _sat(footway, 4.0),
        "user_reports": DEFAULT_REPORTS,
    }


def proxy_score(agg: list[float], night: bool) -> float:
    f = factors(agg, night)
    w = NIGHT_WEIGHTS if night else DAY_WEIGHTS
    score = sum(w[k] * f[k] for k in w)
    return score * (NIGHT_MULTIPLIER if night else 1.0)
