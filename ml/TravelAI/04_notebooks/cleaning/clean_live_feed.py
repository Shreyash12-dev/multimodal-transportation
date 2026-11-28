"""D8 live vehicle positions -> stop arrival delays (actual - scheduled) -> processed/live_feed_clean_<date>.parquet.

Inputs: raw/live_feed/*.csv and raw/live_bus/live_bus_*.csv (worker live_bus_poll_job, GTFS-Realtime): timestamp,
vehicle_id, route_id, trip_id, lat, lon.  Timetable: the Pune GTFS in interim/gtfs (ml.training.lookups).

Method (the delay model's training label, Doc 1 Model 2):
1. Positions -> IST, ids prefixed, rows without trip_id or coordinates dropped, duplicates dropped.
2. Each position is matched to the stops of its own trip; the first time the vehicle is within 80 m of a stop on
   a service day is its actual arrival there.
3. delay_min = actual arrival - scheduled time (GTFS departure_time on that service day).
4. Delays outside -10 .. 120 min are mismatches (wrong day, a trip id reused) and are dropped.
Output: city, mode, route_id, trip_id, stop_id, stop_sequence, service_date, scheduled, actual, delay_min.
"""

from __future__ import annotations

import pandas as pd
from _clean_common import prefixed, read_raw, save, to_ist

from ml.training import lookups

MATCH_M = 80.0
DELAY_RANGE = (-10.0, 120.0)


def clean(raw: pd.DataFrame, timetable: pd.DataFrame | None = None) -> pd.DataFrame:
    cols = ["city", "mode", "route_id", "trip_id", "stop_id", "stop_sequence", "service_date", "scheduled",
            "actual", "delay_min"]
    if raw.empty:
        return pd.DataFrame(columns=cols)
    tt = lookups.timetable() if timetable is None else timetable
    pos = raw.copy()
    pos["timestamp"] = to_ist(pos["timestamp"])
    for c in ("lat", "lon"):
        pos[c] = pd.to_numeric(pos[c], errors="coerce")
    pos = pos.dropna(subset=["timestamp", "trip_id", "lat", "lon"])
    pos["trip_id"] = [prefixed("pune", t) for t in pos["trip_id"]]
    pos = pos.drop_duplicates(subset=["trip_id", "timestamp"])
    pos["service_date"] = pos["timestamp"].dt.normalize()
    m = pos.merge(tt[["trip_id", "route_id", "stop_id", "stop_sequence", "dep_min", "mode"]], on="trip_id",
                  suffixes=("_feed", ""))
    if m.empty:
        return pd.DataFrame(columns=cols)
    stops = lookups.stops().set_index("stop_id")
    m = m[m["stop_id"].isin(stops.index)]
    m["dist_m"] = lookups.haversine_np(m["lat"], m["lon"], stops.loc[m["stop_id"], "lat"].to_numpy(),
                                       stops.loc[m["stop_id"], "lon"].to_numpy()) * 1000
    m = m[m["dist_m"] <= MATCH_M]
    arr = (m.groupby(["trip_id", "service_date", "stop_id"], as_index=False)
            .agg(actual=("timestamp", "min"), route_id=("route_id", "first"), stop_sequence=("stop_sequence", "first"),
                 dep_min=("dep_min", "first"), mode=("mode", "first")))
    arr["scheduled"] = arr["service_date"] + pd.to_timedelta(arr["dep_min"], unit="min")
    arr["delay_min"] = ((arr["actual"] - arr["scheduled"]).dt.total_seconds() / 60).round(1)
    arr = arr[arr["delay_min"].between(*DELAY_RANGE)]
    arr["city"] = "pune"
    return arr[cols].sort_values(["trip_id", "service_date", "stop_sequence"]).reset_index(drop=True)


def main() -> None:
    raw = pd.concat([read_raw("live_feed"), read_raw("live_bus", "live_bus_*.csv")], ignore_index=True)
    save(clean(raw), "live_feed")


if __name__ == "__main__":
    main()
