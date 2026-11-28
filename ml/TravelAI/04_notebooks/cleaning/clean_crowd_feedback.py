"""D10 crowd feedback -> processed/crowd_feedback_clean_<date>.parquet (Doc 1 §6 D10 step 4).

Input: raw/crowd_feedback/crowd_feedback_*.csv (nightly export, Backend Guide §10.5; Google Form exports use
the same columns): city, route_id, stop_id, time, crowd, could_board. No user id.

Rules:
- crowd label mapping (Doc 1): Empty / Seats (available) -> Low, Standing -> Medium, Packed -> High.
  Values are matched case-insensitively; the in-app enum (empty, seats, standing, packed) also maps.
  Unknown values are dropped.
- time -> IST; rows without a parsable time, route_id or stop_id are dropped.
- IDs get the city prefix (PUN:/MUM:/NSK:) when the export lacks it.
- could_board -> bool (missing stays missing).
- exact duplicates (same city, route, stop, minute, crowd) are dropped: double taps.
"""

from __future__ import annotations

import pandas as pd
from _clean_common import prefixed, read_raw, save, to_ist, yes_no

CROWD_MAP = {
    "empty": "Low",
    "seats": "Low",
    "seats available": "Low",
    "seat available": "Low",
    "standing": "Medium",
    "packed": "High",
}
LOAD_MIDPOINT = {"Low": 30.0, "Medium": 62.0, "High": 90.0}  # load_pct proxy for the regressor (taps have no %)


def clean(raw: pd.DataFrame) -> pd.DataFrame:
    cols = ["city", "route_id", "trip_id", "stop_id", "time", "crowd_raw", "crowd_level", "load_pct", "could_board"]
    if raw.empty:
        return pd.DataFrame(columns=cols)
    df = raw.copy()
    df["city"] = df["city"].fillna("pune").str.strip().str.lower()
    df["crowd_raw"] = df["crowd"].astype(str).str.strip()
    df["crowd_level"] = df["crowd_raw"].str.lower().map(CROWD_MAP)
    df["time"] = to_ist(df["time"])
    df = df.dropna(subset=["crowd_level", "time", "route_id", "stop_id"])
    df = df[df["city"].isin(["pune", "mumbai", "nashik"])]
    df["route_id"] = [prefixed(c, r) for c, r in zip(df["city"], df["route_id"], strict=True)]
    df["stop_id"] = [prefixed(c, s) for c, s in zip(df["city"], df["stop_id"], strict=True)]
    df["trip_id"] = (
        [prefixed(c, t) if isinstance(t, str) and t else None for c, t in zip(df["city"], df["trip_id"], strict=True)]
        if "trip_id" in df
        else None
    )
    df["could_board"] = yes_no(df["could_board"]) if "could_board" in df else None
    df["load_pct"] = df["crowd_level"].map(LOAD_MIDPOINT)
    df["minute"] = df["time"].dt.floor("min")
    df = df.drop_duplicates(subset=["city", "route_id", "stop_id", "minute", "crowd_level"])
    return df[cols].sort_values("time").reset_index(drop=True)


def main() -> None:
    save(clean(read_raw("crowd_feedback", "crowd_feedback_*.csv")), "crowd_feedback")


if __name__ == "__main__":
    main()
