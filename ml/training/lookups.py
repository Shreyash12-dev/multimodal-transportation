"""Reference tables for cleaning, simulation and feature building, read from the local TravelAI mirror.

All IDs get the city prefix (PUN:) exactly like the backend loaders. Every reader returns an empty frame when
its source is missing, so the pipeline still runs on a fresh clone (simulation then uses fallbacks).
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.stubs._common import grid_cell
from ml.training.paths import INTERIM, PROCESSED, RAW, REPO_ROOT

CITY_PREFIX = {"pune": "PUN:", "mumbai": "MUM:", "nashik": "NSK:"}
FEEDS = {"pmpml": "bus", "punemetro": "metro"}

# gazetteer kind -> crowd stop type / last-mile area type
STOP_TYPE_OF_KIND = {
    "rail_station": "station",
    "metro_station": "station",
    "bus_station": "station",
    "it_park": "it_park",
    "college": "college",
    "university": "college",
    "market": "market",
    "mall": "market",
}
AREA_PRIORITY = ("station", "market", "college", "it_park")
STOP_TYPE_RADIUS_KM = 0.4


def _read_csv(path: Path, **kw: Any) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, comment=None, **kw)


def haversine_np(lat1: Any, lon1: Any, lat2: Any, lon2: Any) -> Any:
    lat1, lon1, lat2, lon2 = (np.radians(np.asarray(v, dtype=float)) for v in (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * np.arcsin(np.sqrt(a))


# ---------------------------------------------------------------- GTFS (interim, Pune)
@lru_cache(maxsize=1)
def stops() -> pd.DataFrame:
    """stop_id (prefixed), stop_name, lat, lon, mode for every Pune bus and metro stop."""
    frames = []
    for feed, mode in FEEDS.items():
        df = _read_csv(INTERIM / "gtfs" / feed / "stops.txt", dtype={"stop_id": str})
        if df.empty:
            continue
        frames.append(
            pd.DataFrame(
                {
                    "stop_id": "PUN:" + df["stop_id"],
                    "stop_name": df["stop_name"],
                    "lat": df["stop_lat"].astype(float),
                    "lon": df["stop_lon"].astype(float),
                    "mode": mode,
                }
            )
        )
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["stop_id", "lat", "lon"])


def _minutes(hms: pd.Series) -> pd.Series:
    parts = hms.str.split(":", expand=True).astype(int)
    return parts[0] * 60 + parts[1] + parts[2] / 60.0


@lru_cache(maxsize=1)
def timetable() -> pd.DataFrame:
    """One row per (trip, stop): route_id, trip_id, service_id, direction_id, stop_id, stop_sequence,
    stops_total, dep_min (minutes after midnight), dist_km (shape distance), mode, and the scheduled gaps to
    the previous / next trip of the same route and direction at that stop (prev_gap_min, next_gap_min)."""
    frames = []
    for feed, mode in FEEDS.items():
        base = INTERIM / "gtfs" / feed
        st = _read_csv(base / "stop_times.txt", dtype={"trip_id": str, "stop_id": str})
        trips = _read_csv(base / "trips.txt", dtype={"trip_id": str, "route_id": str, "service_id": str})
        if st.empty or trips.empty:
            continue
        df = st.merge(trips[["trip_id", "route_id", "service_id", "direction_id"]], on="trip_id")
        df["dep_min"] = _minutes(df["departure_time"])
        df["dist_km"] = df["shape_dist_traveled"].astype(float)
        df["stops_total"] = df.groupby("trip_id")["stop_sequence"].transform("max")
        df["mode"] = mode
        for col in ("trip_id", "route_id", "stop_id"):
            df[col] = "PUN:" + df[col]
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    tt = pd.concat(frames, ignore_index=True)
    tt = tt.sort_values(["route_id", "direction_id", "service_id", "stop_id", "dep_min"])
    grp = tt.groupby(["route_id", "direction_id", "service_id", "stop_id"])["dep_min"]
    tt["prev_gap_min"] = (tt["dep_min"] - grp.shift(1)).fillna(30.0).clip(upper=90.0)
    tt["next_gap_min"] = (grp.shift(-1) - tt["dep_min"]).fillna(30.0).clip(upper=90.0)
    cols = [
        "route_id",
        "trip_id",
        "service_id",
        "direction_id",
        "stop_id",
        "stop_sequence",
        "stops_total",
        "dep_min",
        "dist_km",
        "mode",
        "prev_gap_min",
        "next_gap_min",
    ]
    return tt[cols].sort_values(["trip_id", "stop_sequence"]).reset_index(drop=True)


# ---------------------------------------------------------------- gazetteer -> stop / area types
@lru_cache(maxsize=1)
def gazetteer() -> pd.DataFrame:
    df = _read_csv(PROCESSED / "gazetteer_pune.csv")
    if df.empty:
        return df
    df = df.dropna(subset=["lat", "lon"])
    df["type"] = df["kind"].map(STOP_TYPE_OF_KIND)
    return df


def stop_types() -> dict[str, str]:
    """stop_id -> station / it_park / college / market / other: the type of the nearest typed gazetteer
    place within 400 m (metro stops are always stations)."""
    st, gz = stops(), gazetteer()
    out: dict[str, str] = {}
    typed = gz.dropna(subset=["type"]) if not gz.empty else gz
    for row in st.itertuples():
        if row.mode == "metro":
            out[row.stop_id] = "station"
            continue
        kind = "other"
        if not typed.empty:
            d = haversine_np(row.lat, row.lon, typed["lat"].to_numpy(), typed["lon"].to_numpy())
            i = int(np.argmin(d))
            if d[i] <= STOP_TYPE_RADIUS_KM:
                kind = str(typed["type"].iloc[i])
        out[row.stop_id] = kind
    return out


def area_types() -> dict[str, str]:
    """~500 m grid cell -> area type from the gazetteer places inside it (station > market > college >
    it_park); cells without a typed place are residential (not stored)."""
    gz = gazetteer()
    if gz.empty:
        return {}
    out: dict[str, str] = {}
    typed = gz.dropna(subset=["type"])
    for row in typed.itertuples():
        cell = grid_cell(float(row.lat), float(row.lon))
        cur = out.get(cell)
        if cur is None or AREA_PRIORITY.index(str(row.type)) < AREA_PRIORITY.index(cur):
            out[cell] = str(row.type)
    for row in stops().itertuples():  # metro and rail stops make their cell a station area
        if row.mode == "metro":
            out[grid_cell(float(row.lat), float(row.lon))] = "station"
    return out


@lru_cache(maxsize=1)
def auto_stands() -> pd.DataFrame:
    return _read_csv(PROCESSED / "auto_stands_pune.csv")


def nearest_stand_m(lat: Any, lon: Any) -> Any:
    st = auto_stands()
    if st.empty:
        return np.full(np.shape(lat), 300.0)
    d = haversine_np(
        np.asarray(lat, dtype=float)[:, None],
        np.asarray(lon, dtype=float)[:, None],
        st["lat"].to_numpy()[None, :],
        st["lon"].to_numpy()[None, :],
    )
    return d.min(axis=1) * 1000.0


# ---------------------------------------------------------------- weather and holidays
@lru_cache(maxsize=1)
def weather() -> pd.DataFrame:
    """Hourly Pune weather (D6, Open-Meteo): index = hour (tz-aware IST), columns rain_mm, temp_c."""
    files = sorted((RAW / "weather").glob("pune_*.csv")) + sorted(
        (RAW / "weather").glob("weather_pune_*.csv")
    )
    frames = [pd.read_csv(f) for f in files]
    if not frames:
        return pd.DataFrame(columns=["rain_mm", "temp_c"])
    df = pd.concat(frames, ignore_index=True)
    df["time"] = pd.to_datetime(df["time"], utc=True).dt.tz_convert("Asia/Kolkata")
    df = df.drop_duplicates("time").set_index("time").sort_index()
    return df.rename(columns={"precipitation_mm": "rain_mm", "temperature_2m_c": "temp_c"})[
        ["rain_mm", "temp_c"]
    ]


def weather_at(times: pd.Series) -> pd.DataFrame:
    """rain_mm / temp_c at each time (hour floor); dry 27 C when the hour is not in the archive."""
    w = weather()
    hours = pd.to_datetime(times).dt.floor("h")
    if w.empty:
        return pd.DataFrame({"rain_mm": 0.0, "temp_c": 27.0}, index=times.index)
    found = w.reindex(hours.to_numpy())
    return pd.DataFrame(
        {
            "rain_mm": found["rain_mm"].fillna(0.0).to_numpy(),
            "temp_c": found["temp_c"].fillna(27.0).to_numpy(),
        },
        index=times.index,
    )


@lru_cache(maxsize=1)
def holidays() -> dict[str, tuple[bool, str]]:
    """date (YYYY-MM-DD) -> (is_holiday, event_flag) for Pune (rows with an empty city apply everywhere)."""
    df = _read_csv(PROCESSED / "holidays_events.csv", dtype=str).fillna("")
    out: dict[str, tuple[bool, str]] = {}
    for row in df.itertuples():
        if row.city not in ("", "pune"):
            continue
        is_hol, flag = out.get(row.date, (False, "none"))
        if row.kind in ("public_holiday", "state_office_holiday"):
            is_hol = True
        if row.event_flag and row.event_flag != "none":
            flag = row.event_flag
        out[row.date] = (is_hol, flag)
    return out


def holiday_at(times: pd.Series) -> pd.DataFrame:
    table = holidays()
    keys = pd.to_datetime(times).dt.strftime("%Y-%m-%d")
    vals = [table.get(k, (False, "none")) for k in keys]
    return pd.DataFrame(
        {"is_holiday": [v[0] for v in vals], "event_flag": [v[1] for v in vals]}, index=times.index
    )


# ---------------------------------------------------------------- OSM safety grid
GRID_COUNTS = ("street_lamp", "lit_way", "police", "hospital", "clinic", "shop", "shop_24h", "footway")
GRID_STEP = 0.005


@lru_cache(maxsize=1)
def safety_grid() -> pd.DataFrame:
    """processed/safety_grid_pune.csv (D12 OSM counts per ~500 m cell) with lat/lon cell centres."""
    df = _read_csv(PROCESSED / "safety_grid_pune.csv", dtype={"cell": str})
    if df.empty:
        return df
    latlon = df["cell"].str.split(",", expand=True).astype(float)
    df["lat"], df["lon"] = latlon[0], latlon[1]
    return df


def neighbourhood_cells() -> dict[str, list[float]]:
    """cell -> 3 x 3 neighbourhood sums of GRID_COUNTS + km to the nearest police cell (SAFETY_AGG order)."""
    g = safety_grid()
    if g.empty:
        return {}
    counts = {row.cell: [float(getattr(row, c)) for c in GRID_COUNTS] for row in g.itertuples()}
    police = g[g["police"] > 0][["lat", "lon"]].to_numpy()
    out: dict[str, list[float]] = {}
    for row in g.itertuples():
        total = [0.0] * len(GRID_COUNTS)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                key = grid_cell(row.lat + di * GRID_STEP, row.lon + dj * GRID_STEP)
                for k, v in enumerate(counts.get(key, ())):
                    total[k] += v
        dist = (
            float(haversine_np(row.lat, row.lon, police[:, 0], police[:, 1]).min())
            if len(police)
            else math.nan
        )
        out[row.cell] = [*total, round(dist, 3)]
    return out


def police_points() -> list[list[float]]:
    g = safety_grid()
    if g.empty:
        return []
    pts: list[list[float]] = g[g["police"] > 0][["lat", "lon"]].round(4).to_numpy().tolist()
    return pts


# ---------------------------------------------------------------- corridors (D9)
def corridors(city: str = "pune") -> list[dict[str, Any]]:
    path = REPO_ROOT / "worker" / "corridors.json"
    if not path.exists():
        return []
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("cities", {}).get(city, []))
