"""D11 auto / cab wait survey -> processed/lastmile_survey_clean_<date>.parquet.

Input: raw/lastmile_survey/*.csv (volunteer sheets, Doc 1 §6 D11): lat, lon, time, vehicle, wait_min, got_ride.
The *_template_* files only hold '#' example lines and the auto-stand sheet has other columns: both are skipped.

Rules:
- lat/lon must fall inside Pune, Mumbai or Nashik (city is derived from the box); rounded to 3 decimals.
- time -> IST; vehicle auto | cab (rickshaw / rick -> auto, taxi / ola / uber -> cab).
- wait_min 0-90 (longer means the volunteer gave up: kept as 90 with got_ride = no); missing wait with
  got_ride = no is also set to 90.
- got_ride yes / no -> bool.
- nearest_auto_stand_m: metres to the nearest stand in processed/auto_stands_pune.csv (what the backend sends).
"""

from __future__ import annotations

import pandas as pd
from _clean_common import city_of, read_raw, save, to_ist, yes_no

from ml.training import lookups

VEHICLE_MAP = {"auto": "auto", "rickshaw": "auto", "rick": "auto", "auto rickshaw": "auto", "cab": "cab",
               "taxi": "cab", "ola": "cab", "uber": "cab"}
GAVE_UP_MIN = 90.0


def clean(raw: pd.DataFrame) -> pd.DataFrame:
    cols = ["city", "lat", "lon", "time", "vehicle", "wait_min", "got_ride", "nearest_auto_stand_m"]
    needed = {"lat", "lon", "time", "vehicle", "wait_min", "got_ride"}
    if raw.empty or not needed.issubset(raw.columns):
        return pd.DataFrame(columns=cols)
    df = raw[list(needed)].copy()
    for c in ("lat", "lon", "wait_min"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["time"] = to_ist(df["time"])
    df["vehicle"] = df["vehicle"].astype(str).str.strip().str.lower().map(VEHICLE_MAP)
    df["got_ride"] = yes_no(df["got_ride"])
    df = df.dropna(subset=["lat", "lon", "time", "vehicle", "got_ride"])
    df.loc[df["wait_min"].isna() & ~df["got_ride"].astype(bool), "wait_min"] = GAVE_UP_MIN
    df = df.dropna(subset=["wait_min"])
    df = df[df["wait_min"] >= 0]
    df.loc[df["wait_min"] > GAVE_UP_MIN, ["wait_min", "got_ride"]] = [GAVE_UP_MIN, False]
    df["city"] = [city_of(a, b) for a, b in zip(df["lat"], df["lon"], strict=True)]
    df = df.dropna(subset=["city"])
    df["lat"], df["lon"] = df["lat"].round(3), df["lon"].round(3)
    df["got_ride"] = df["got_ride"].astype(bool)
    df["nearest_auto_stand_m"] = lookups.nearest_stand_m(df["lat"].to_numpy(), df["lon"].to_numpy()).round()
    return df[cols].sort_values("time").reset_index(drop=True)


def main() -> None:
    save(clean(read_raw("lastmile_survey")), "lastmile_survey")


if __name__ == "__main__":
    main()
