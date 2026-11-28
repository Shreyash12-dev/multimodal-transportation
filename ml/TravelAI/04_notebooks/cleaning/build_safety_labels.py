"""Safety labels (Doc 1 Model 4: "there is no standard label, so document your assumptions").

Output: processed/safety_labels_clean_<date>.parquet with city, cell, lat, lon, night, time, label (0-1, 1 =
safest), label_source, is_simulated. Assumptions are written up in 00_docs/safety_label_assumptions.md.

Label sources, best first:
1. survey  - raw/safety/safety_survey_*.csv: lat, lon, time, rating (1-5, 5 = felt very safe). label =
   (rating - 1) / 4. Real, is_simulated = false.
2. reports - user safety reports (in-app, later): same columns with rating; same mapping.
3. osm_proxy - when no survey exists: an expert-weighted index of OSM features per ~500 m cell (3 x 3
   neighbourhood) for day and for night (ml/training/features/safety_factors.py). is_simulated = TRUE: it encodes
   our assumptions, not observed safety. The simulator (ml/training/simulate.py sim_safety) samples stops and
   short routes over these cells and adds survey-like noise.

Assumptions of the proxy (each is a guess to be replaced by survey data):
- A1 lighting: street lamps and lit ways in the neighbourhood -> safer, saturating (6 lamp-equivalents ~ 63 %).
- A2 activity: by day shops, hospitals and clinics mean people around; at night only 24 h shops and hospitals.
- A3 police: safety falls with distance to the nearest police station, exp(-km / 2).
- A4 footpaths: mapped footways -> safer walking.
- A5 weights: day 0.15 lighting / 0.40 activity / 0.30 police / 0.15 footpath; night 0.40 / 0.25 / 0.25 / 0.10,
  and night scores x 0.9.
- A6 OSM coverage bias: unmapped areas look unsafe. This is the biggest known flaw of the proxy.
- A7 no crime data is used (no open, licensed per-area source for Pune at this time).
"""

from __future__ import annotations

import pandas as pd
from _clean_common import city_of, read_raw, save, to_ist

from app.stubs._common import grid_cell
from ml.training import lookups
from ml.training.features.safety_factors import proxy_score


def survey_labels(raw: pd.DataFrame) -> pd.DataFrame:
    cols = ["city", "cell", "lat", "lon", "night", "time", "label", "label_source", "is_simulated"]
    if raw.empty or not {"lat", "lon", "time", "rating"}.issubset(raw.columns):
        return pd.DataFrame(columns=cols)
    df = raw.copy()
    for c in ("lat", "lon", "rating"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["time"] = to_ist(df["time"])
    df = df.dropna(subset=["lat", "lon", "time", "rating"])
    df = df[df["rating"].between(1, 5)]
    df["city"] = [city_of(a, b) for a, b in zip(df["lat"], df["lon"], strict=True)]
    df = df.dropna(subset=["city"])
    from app.utils.sunset import is_night

    df["night"] = [is_night(c, t.to_pydatetime()) for c, t in zip(df["city"], df["time"], strict=True)]
    df["cell"] = [grid_cell(a, b) for a, b in zip(df["lat"], df["lon"], strict=True)]
    df["label"] = (df["rating"] - 1) / 4
    df["label_source"] = "survey"
    df["is_simulated"] = False
    return df[cols].reset_index(drop=True)


def proxy_labels() -> pd.DataFrame:
    cells = lookups.neighbourhood_cells()
    rows = []
    for cell, agg in cells.items():
        lat, lon = (float(v) for v in cell.split(","))
        for night in (False, True):
            rows.append({"city": "pune", "cell": cell, "lat": lat, "lon": lon, "night": night, "time": pd.NaT,
                         "label": round(proxy_score(agg, night), 4), "label_source": "osm_proxy",
                         "is_simulated": True})
    return pd.DataFrame(rows)


def main() -> None:
    survey = survey_labels(read_raw("safety", "safety_survey_*.csv"))
    if len(survey):
        save(survey, "safety_labels")
        return
    print("safety: no survey ratings yet -> OSM proxy labels (is_simulated = true, see the assumptions A1-A7)")
    save(proxy_labels(), "safety_labels")


if __name__ == "__main__":
    main()
