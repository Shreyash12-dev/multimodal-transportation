"""D9 traffic polls + sample trips -> processed/traffic_clean_<date>.parquet and eta_trips_clean_<date>.parquet.

Inputs:
- raw/traffic/traffic_<city>_<date>.csv (worker traffic_poll_job every 15 min): timestamp, corridor_id,
  api_eta_min, distance_km.
- raw/traffic/sample_trips_*.csv (the ETA label, Doc 1 Model 3 "real trip durations vs API estimate"):
  start_time, city, vehicle (auto|cab), origin_lat, origin_lon, dest_lat, dest_lon, distance_km, api_eta_min,
  actual_min. Recorded by volunteers / app trip logs; coordinates rounded to 3 decimals (privacy rule 10).

Rules:
- polls: drop non-positive or absurd values (api_eta_min > 240, distance_km > 80, speed > 90 km/h);
  timestamps -> IST; duplicates per (corridor, timestamp) dropped; corridor ends joined from
  worker/corridors.json; speed_kmph added.
- trips: same sanity limits; actual/api ratio kept within 0.4-4 (GPS glitches outside); vehicle must be auto
  or cab; city filled from the origin when missing.
"""

from __future__ import annotations

import pandas as pd
from _clean_common import city_of, read_raw, save, to_ist

from ml.training import lookups


def _num(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    for c in cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def clean_polls(raw: pd.DataFrame) -> pd.DataFrame:
    cols = ["city", "timestamp", "corridor_id", "api_eta_min", "distance_km", "speed_kmph", "from_lat", "from_lon",
            "to_lat", "to_lon"]
    if raw.empty:
        return pd.DataFrame(columns=cols)
    df = _num(raw.copy(), ["api_eta_min", "distance_km"])
    df["timestamp"] = to_ist(df["timestamp"])
    df = df.dropna(subset=["timestamp", "corridor_id", "api_eta_min", "distance_km"])
    df = df[(df["api_eta_min"] > 0) & (df["api_eta_min"] <= 240) & (df["distance_km"] > 0) & (df["distance_km"] <= 80)]
    df["speed_kmph"] = df["distance_km"] / df["api_eta_min"] * 60
    df = df[df["speed_kmph"] <= 90]
    df = df.drop_duplicates(subset=["corridor_id", "timestamp"])
    ends = {}
    for city in ("pune", "mumbai", "nashik"):
        for c in lookups.corridors(city):
            ends[c["id"]] = (city, *c["from"], *c["to"])
    df["city"] = df["corridor_id"].map(lambda c: ends.get(c, (None,))[0])
    for i, name in enumerate(["from_lat", "from_lon", "to_lat", "to_lon"], start=1):
        df[name] = df["corridor_id"].map(lambda c, i=i: ends[c][i] if c in ends else None)
    return df[cols].sort_values(["corridor_id", "timestamp"]).reset_index(drop=True)


def clean_trips(raw: pd.DataFrame) -> pd.DataFrame:
    cols = ["city", "vehicle", "start_time", "origin_lat", "origin_lon", "dest_lat", "dest_lon", "distance_km",
            "api_eta_min", "actual_min"]
    if raw.empty:
        return pd.DataFrame(columns=cols)
    df = _num(raw.copy(), ["origin_lat", "origin_lon", "dest_lat", "dest_lon", "distance_km", "api_eta_min",
                           "actual_min"])
    df["start_time"] = to_ist(df["start_time"])
    df["vehicle"] = df["vehicle"].str.strip().str.lower()
    df = df.dropna(subset=["start_time", "origin_lat", "origin_lon", "dest_lat", "dest_lon", "distance_km",
                           "actual_min"])
    df["api_eta_min"] = df["api_eta_min"].fillna(0.0)
    df = df[df["vehicle"].isin(["auto", "cab"]) & (df["distance_km"] > 0) & (df["distance_km"] <= 80)]
    df = df[(df["actual_min"] > 0) & (df["actual_min"] <= 300)]
    ratio = df["actual_min"] / df["api_eta_min"].where(df["api_eta_min"] > 0)
    df = df[ratio.isna() | ratio.between(0.4, 4.0)]
    if "city" not in df:
        df["city"] = None
    df["city"] = [c if isinstance(c, str) and c else city_of(a, b)
                  for c, a, b in zip(df["city"], df["origin_lat"], df["origin_lon"], strict=True)]
    df = df.dropna(subset=["city"])
    for c in ("origin_lat", "origin_lon", "dest_lat", "dest_lon"):
        df[c] = df[c].round(3)
    return df[cols].sort_values("start_time").reset_index(drop=True)


def main() -> None:
    save(clean_polls(read_raw("traffic", "traffic_*.csv")), "traffic")
    save(clean_trips(read_raw("traffic", "sample_trips_*.csv")), "eta_trips")


if __name__ == "__main__":
    main()
