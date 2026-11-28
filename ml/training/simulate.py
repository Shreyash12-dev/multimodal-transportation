"""Simulated training data per model (Doc 1 §8 "If data is too thin"), always flagged is_simulated = true.

    python -m ml.training.simulate [--model crowd] [--n 30000] [--seed 7]
        -> 01_data/processed/sim/<model>_sim_<date>.parquet

Each row holds one contract input item (column `item`, JSON, exactly the contracts/models/<model>.input.json
shape) plus its labels. Inputs are built from the real Pune data on disk (GTFS timetables and stops,
gazetteer,
auto stands, OSM safety grid, D6 hourly weather, D7 holidays), so IDs, gaps, distances and weather are
realistic. Labels come from the stub rules (app/stubs constants), with:

- the lookups the stubs do not have at serving time yet (stop types, area types, OSM factors), and
- effects the rules leave out (route reliability, hour-of-day detail, short-trip ETA overhead, persona
choice),
- seeded noise (lognormal / normal / tap mistakes).

A model trained on this data only proves the pipeline works. It is never presented as accurate (CLAUDE.md
rule 11), and approve_model.py refuses it for production.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

from app.stubs import crowd_stub, delay_stub, lastmile_stub
from app.stubs._common import clip, grid_cell, hour_band, parse_time
from app.utils.sunset import is_night
from ml.training import lookups
from ml.training.features.safety_factors import proxy_score
from ml.training.features.specs import cell_aggregates, eta_base_min
from ml.training.paths import PROCESSED, today

SIM_DIR = PROCESSED / "sim"
START = pd.Timestamp("2025-11-01", tz="Asia/Kolkata")
END = pd.Timestamp("2026-11-26", tz="Asia/Kolkata")
BBOX = (18.43, 18.65, 73.70, 73.98)  # Pune lat/lon box for random points
SERVICE_OF_DAY = {5: "SA", 6: "SU"}  # else WK

# hour-of-day weights for trips (06-22 busy, peaks heavier)
HOUR_W = np.array([1, 1, 1, 1, 1, 2, 5, 9, 12, 12, 9, 7, 7, 7, 7, 8, 10, 12, 12, 10, 7, 5, 3, 2], dtype=float)


def _rng(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


def random_times(rng: np.random.Generator, n: int, hour_weights: np.ndarray | None = None) -> pd.Series:
    days = rng.integers(0, (END - START).days, n)
    w = HOUR_W if hour_weights is None else hour_weights
    hours = rng.choice(24, n, p=w / w.sum())
    minutes = rng.integers(0, 60, n)
    ts = START + pd.to_timedelta(days, "D") + pd.to_timedelta(hours * 60 + minutes, "min")
    return pd.Series(ts)


def iso(ts: pd.Timestamp) -> str:
    return str(ts.tz_convert("Asia/Kolkata").isoformat(timespec="seconds"))


def context(times: pd.Series) -> pd.DataFrame:
    """Real weather (D6) and holidays/events (D7) at each time."""
    return pd.concat([lookups.weather_at(times), lookups.holiday_at(times)], axis=1)


def route_effects(rng: np.random.Generator, ids: list[str], sigma: float) -> dict[str, float]:
    return {r: float(rng.lognormal(0.0, sigma)) for r in sorted(ids)}


def frame(items: list[dict[str, Any]], labels: dict[str, Any], seed: int) -> pd.DataFrame:
    df = pd.DataFrame({"item": [json.dumps(i, ensure_ascii=False) for i in items], **labels})
    df["is_simulated"] = True
    df["source"] = f"simulate.py seed={seed}"
    return df


# ---------------------------------------------------------------- crowd
LOAD_LABEL_SIGMA = 0.10
TAP_MISTAKE = 0.06


def true_load(item: dict[str, Any], stop_type: str, route_factor: float) -> float:
    """The crowd stub's formula with the real stop type and a route effect (the stub has neither yet)."""
    s = crowd_stub
    city, when = item["city"], parse_time(item["departure_time"])
    band = hour_band(city, when, item["is_holiday"])
    gap = item["prev_bus_gap_min"] + item["live_delay_min"]
    gap_factor = clip(0.7 + 0.03 * gap, 0.7, 1.6)
    position = clip(item["stop_sequence"] / max(1, item["stops_total"]), 0.0, 1.0)
    position_factor = 0.75 + 0.5 * math.sin(math.pi * position)
    rain_factor = 1.0 + 0.02 * min(item["weather"]["rain_mm"], 10.0)
    day = 0.75 if when.weekday() >= 5 else 1.0
    day *= 0.7 if item["is_holiday"] else 1.0
    day *= 1.2 if item["event_flag"] != "none" else 1.0
    if item["event_flag"] in ("festival", "festival_major") and stop_type in ("market", "station"):
        day *= 1.15
    if item["event_flag"] == "exam" and stop_type == "college":
        day *= 1.2
    bus = s.BUS_TYPE_FACTOR.get(item["bus_type"], 1.0)
    pop = s.STOP_POPULARITY.get(stop_type, 1.0)
    return float(
        s.BASE_LOAD[band] * gap_factor * pop * position_factor * rain_factor * day * bus * route_factor
    )


def sim_crowd(n: int, seed: int) -> pd.DataFrame:
    rng = _rng(seed)
    tt = lookups.timetable()
    tt = tt[(tt["mode"] == "bus") & (tt["stop_sequence"] < tt["stops_total"])].reset_index(drop=True)
    types = lookups.stop_types()
    routes = route_effects(rng, tt["route_id"].unique().tolist(), 0.12)
    days = START + pd.to_timedelta(rng.integers(0, (END - START).days, n), "D")
    services = pd.Series([SERVICE_OF_DAY.get(d.weekday(), "WK") for d in days])
    picks = np.empty(n, dtype=int)
    for svc, idx in services.groupby(services).groups.items():
        pool = np.flatnonzero(tt["service_id"].to_numpy() == svc)
        if len(pool) == 0:
            pool = np.arange(len(tt))
        picks[np.asarray(list(idx))] = rng.choice(pool, len(idx))
    rows = tt.iloc[picks].reset_index(drop=True)
    times = pd.Series(days) + pd.to_timedelta(rows["dep_min"].round(), "min")
    ctx = context(times)
    items, load, level = [], [], []
    bus_types = rng.choice(["standard", "ac", "electric", "midi"], n, p=[0.8, 0.08, 0.07, 0.05])
    for i, r in rows.iterrows():
        delay = 0.0 if rng.random() < 0.65 else float(round(rng.exponential(4.0)))
        item: dict[str, Any] = {
            "city": "pune",
            "route_id": r["route_id"],
            "trip_id": r["trip_id"],
            "stop_id": r["stop_id"],
            "stop_sequence": int(r["stop_sequence"]),
            "stops_total": int(r["stops_total"]),
            "departure_time": iso(times[i]),
            "prev_bus_gap_min": float(round(r["prev_gap_min"] * rng.uniform(0.85, 1.15))),
            "next_bus_gap_min": float(round(r["next_gap_min"] * rng.uniform(0.85, 1.15))),
            "live_delay_min": delay,
            "bus_type": str(bus_types[i]),
            "weather": {
                "rain_mm": round(float(ctx["rain_mm"][i]), 1),
                "temp_c": round(float(ctx["temp_c"][i]), 1),
            },
            "is_holiday": bool(ctx["is_holiday"][i]),
            "event_flag": str(ctx["event_flag"][i]),
        }
        mean = true_load(item, types.get(item["stop_id"], "other"), routes[item["route_id"]])
        noisy = clip(mean * rng.lognormal(0.0, LOAD_LABEL_SIGMA) + rng.normal(0.0, 3.0), 0.0, 100.0)
        lvl = crowd_stub.level_for(noisy)
        if rng.random() < TAP_MISTAKE:  # a rider taps the neighbouring level
            order = ["Low", "Medium", "High"]
            j = order.index(lvl) + (1 if rng.random() < 0.5 else -1)
            lvl = order[min(2, max(0, j))]
        items.append(item)
        load.append(round(noisy, 1))
        level.append(lvl)
    return frame(items, {"crowd_level": level, "load_pct": load}, seed)


# ---------------------------------------------------------------- delay
TRAIN_ROUTES = {  # synthetic suburban rail (no Pune rail GTFS on disk yet)
    "PUN:RL_PUNE_LONAVALA": 18,
    "PUN:RL_PUNE_DAUND": 10,
}


def sim_delay(n: int, seed: int) -> pd.DataFrame:
    rng = _rng(seed)
    tt = lookups.timetable()
    by_trip = {t: g for t, g in tt.groupby("trip_id")} if not tt.empty else {}
    trip_ids = sorted(by_trip)
    trip_mode = {t: str(g["mode"].iloc[0]) for t, g in by_trip.items()}
    bus_trips = [t for t in trip_ids if trip_mode[t] == "bus"]
    metro_trips = [t for t in trip_ids if trip_mode[t] == "metro"]
    route_mode = dict(zip(tt["route_id"], tt["mode"], strict=False)) if not tt.empty else {}
    route_mode.update({r: "train" for r in TRAIN_ROUTES})
    reliability = route_effects(rng, sorted(route_mode), 0.35)
    for r, m in route_mode.items():  # metro runs to a tight timetable: small route effects
        if m == "metro":
            reliability[r] = reliability[r] ** 0.4
    times = random_times(rng, n)
    legs = []
    modes = rng.choice(["bus", "metro", "train"], n, p=[0.7, 0.25, 0.05])
    for i in range(n):
        mode = str(modes[i])
        day = times[i].normalize()
        if mode == "train" or not by_trip:
            mode = "train"
            route = str(rng.choice(sorted(TRAIN_ROUTES)))
            k = TRAIN_ROUTES[route]
            a = int(rng.integers(1, k - 1))
            b = int(rng.integers(a + 1, k + 1))
            dep = times[i]
            travel = float((b - a) * rng.uniform(5, 8))
            from_stop, to_stop, trip = f"{route}_S{a:02d}", f"{route}_S{b:02d}", f"{route}_{dep:%H%M}"
        else:
            trip = str(rng.choice(bus_trips if mode == "bus" else metro_trips))
            g = by_trip[trip]
            m = len(g)
            a = int(rng.integers(0, m - 2))
            b = min(m - 1, a + int(rng.integers(2, 16)))
            ra, rb = g.iloc[a], g.iloc[b]
            route, from_stop, to_stop = str(ra["route_id"]), str(ra["stop_id"]), str(rb["stop_id"])
            dep = day + pd.Timedelta(minutes=float(ra["dep_min"]))
            travel = float(rb["dep_min"] - ra["dep_min"])
        legs.append((mode, route, trip, from_stop, to_stop, dep, travel))
    ctx = context(pd.Series([leg[5] for leg in legs]))
    items, delays, slacks = [], [], []
    for i, (mode, route, trip, from_stop, to_stop, dep, travel) in enumerate(legs):
        item: dict[str, Any] = {
            "city": "pune",
            "mode": mode,
            "route_id": route,
            "trip_id": trip,
            "from_stop_id": from_stop,
            "to_stop_id": to_stop,
            "scheduled_departure": iso(dep),
            "scheduled_travel_min": round(travel, 1),
            "slack_min": float(rng.integers(0, 31)),
            "weather": {
                "rain_mm": round(float(ctx["rain_mm"][i]), 1),
                "temp_c": round(float(ctx["temp_c"][i]), 1),
            },
            "is_holiday": bool(ctx["is_holiday"][i]),
        }
        p50, p90 = _delay_quantiles(item, reliability[route])
        sigma = math.log(max(p90, p50 * 1.05) / p50) / delay_stub.Z90
        d = float(rng.lognormal(math.log(p50), sigma))
        if mode != "bus" and rng.random() < 0.1:
            d = -float(rng.uniform(0.0, 1.0))  # metro / train slightly early
        items.append(item)
        delays.append(round(d, 1))
        slacks.append(item["slack_min"])
    on_time = [d < s for d, s in zip(delays, slacks, strict=True)]
    return frame(items, {"delay_min": delays, "on_time": on_time}, seed)


def _delay_quantiles(item: dict[str, Any], route_factor: float) -> tuple[float, float]:
    """The delay stub's buffer table, plus route reliability and hour detail (evening peak worse)."""
    mode = item["mode"]
    when = parse_time(item["scheduled_departure"])
    band = hour_band(item["city"], when, item["is_holiday"])
    p50, p90 = delay_stub.BUFFER[mode][band]
    if mode == "bus":
        length = clip(item["scheduled_travel_min"] / 30.0, 0.5, 2.0)
        p50, p90 = p50 * length, p90 * length
    rain = min(item["weather"]["rain_mm"], 20.0)
    a50, a90 = delay_stub.RAIN_PER_MM[mode]
    p50, p90 = p50 + 1.5 * a50 * rain, p90 + 1.5 * a90 * rain
    if item["is_holiday"]:
        p50, p90 = p50 * 0.7, p90 * 0.7
    hour_factor = 1.25 if 18 <= when.hour < 20 else 0.85 if 11 <= when.hour < 16 else 1.0
    f = route_factor * hour_factor
    return max(0.2, p50 * f), max(0.4, p90 * f * (1.0 + 0.2 * (route_factor - 1.0)))


# ---------------------------------------------------------------- eta
API_SPEED = {"peak": 18.0, "shoulder": 22.0, "offpeak": 26.0, "night": 32.0}
RATIO_BAND = {"peak": 1.18, "shoulder": 1.10, "offpeak": 1.03, "night": 0.97}


def _od_pairs(rng: np.random.Generator, n: int) -> list[tuple[float, float, float, float]]:
    corridors = lookups.corridors("pune")
    gz = lookups.gazetteer()
    pts = gz[["lat", "lon"]].to_numpy() if not gz.empty else np.array([[18.52, 73.85], [18.59, 73.74]])
    out: list[tuple[float, float, float, float]] = []
    while len(out) < n:
        if corridors and rng.random() < 0.5:
            c = corridors[int(rng.integers(0, len(corridors)))]
            (la, lo), (lb, lob) = c["from"], c["to"]
            if rng.random() < 0.5:
                la, lo, lb, lob = lb, lob, la, lo
        else:
            i, j = rng.integers(0, len(pts), 2)
            (la, lo), (lb, lob) = pts[i], pts[j]
        j1, j2 = rng.normal(0, 0.002, 2), rng.normal(0, 0.002, 2)
        la, lo, lb, lob = la + j1[0], lo + j1[1], lb + j2[0], lob + j2[1]
        km = float(lookups.haversine_np(la, lo, lb, lob))
        if 0.8 <= km <= 30:
            out.append((float(la), float(lo), float(lb), float(lob)))
    return out


def sim_eta(n: int, seed: int) -> pd.DataFrame:
    rng = _rng(seed)
    times = random_times(rng, n)
    ctx = context(times)
    pairs = _od_pairs(rng, n)
    vehicles = rng.choice(["auto", "cab"], n, p=[0.6, 0.4])
    items, actual, ratio = [], [], []
    for i, (la, lo, lb, lob) in enumerate(pairs):
        when = times[i]
        hol = bool(ctx["is_holiday"][i])
        band = hour_band("pune", when.to_pydatetime(), hol)
        dist = float(lookups.haversine_np(la, lo, lb, lob)) * float(rng.uniform(1.2, 1.45))
        api = dist / (API_SPEED[band] * float(rng.lognormal(0, 0.1))) * 60.0
        if rng.random() < 0.06:
            api = 0.0  # traffic API had no answer
        item: dict[str, Any] = {
            "city": "pune",
            "vehicle": str(vehicles[i]),
            "origin": {"lat": round(la, 5), "lon": round(lo, 5)},
            "destination": {"lat": round(lb, 5), "lon": round(lob, 5)},
            "departure_time": iso(when),
            "distance_km": round(dist, 2),
            "api_eta_min": round(api, 1),
            "weather": {
                "rain_mm": round(float(ctx["rain_mm"][i]), 1),
                "temp_c": round(float(ctx["temp_c"][i]), 1),
            },
            "is_holiday": hol,
        }
        r = RATIO_BAND[band] * (
            1.0 + 0.25 * math.exp(-dist / 3.0)
        )  # pickup / parking overhead on short trips
        r *= 1.06 if item["vehicle"] == "auto" else 1.0
        r *= 1.0 + 0.015 * min(item["weather"]["rain_mm"], 20.0)
        if band == "peak" and min(lo, lob) < 73.76:  # Hinjewadi side jams at peak
            r *= 1.08
        r *= float(rng.lognormal(0, 0.13))
        truth = (api if api > 0 else dist / API_SPEED[band] * 60.0) * r
        items.append(item)
        actual.append(round(truth, 1))
        ratio.append(truth / eta_base_min(item))
    return frame(items, {"actual_min": actual, "ratio": ratio}, seed)


# ---------------------------------------------------------------- lastmile
WAIT_SIGMA = 0.55


def _lastmile_points(rng: np.random.Generator, n: int) -> np.ndarray:
    stands, gz = lookups.auto_stands(), lookups.gazetteer()
    out = np.empty((n, 2))
    for i in range(n):
        u = rng.random()
        if u < 0.4 and not stands.empty:
            r = stands.iloc[int(rng.integers(0, len(stands)))]
            out[i] = [r["lat"] + rng.normal(0, 0.0013), r["lon"] + rng.normal(0, 0.0013)]
        elif u < 0.8 and not gz.empty:
            r = gz.iloc[int(rng.integers(0, len(gz)))]
            out[i] = [r["lat"] + rng.normal(0, 0.0018), r["lon"] + rng.normal(0, 0.0018)]
        else:
            out[i] = [rng.uniform(BBOX[0], BBOX[1]), rng.uniform(BBOX[2], BBOX[3])]
    return out


def sim_lastmile(n: int, seed: int) -> pd.DataFrame:
    rng = _rng(seed)
    s = lastmile_stub
    areas = lookups.area_types()
    times = random_times(rng, n)
    ctx = context(times)
    pts = _lastmile_points(rng, n)
    stand_m = lookups.nearest_stand_m(pts[:, 0], pts[:, 1])
    modes = rng.choice(["auto", "cab"], n, p=[0.7, 0.3])
    items, waits, got = [], [], []
    for i in range(n):
        lat, lon = float(pts[i, 0]), float(pts[i, 1])
        item: dict[str, Any] = {
            "city": "pune",
            "point": {"lat": round(lat, 5), "lon": round(lon, 5)},
            "mode": str(modes[i]),
            "time": iso(times[i]),
            "nearest_auto_stand_m": round(float(stand_m[i])),
            "weather": {
                "rain_mm": round(float(ctx["rain_mm"][i]), 1),
                "temp_c": round(float(ctx["temp_c"][i]), 1),
            },
            "is_holiday": bool(ctx["is_holiday"][i]),
        }
        area = areas.get(grid_cell(lat, lon), "residential")
        band = hour_band("pune", times[i].to_pydatetime(), item["is_holiday"])
        is_cab = item["mode"] == "cab"
        rain = min(item["weather"]["rain_mm"], 20.0)
        stand = float(item["nearest_auto_stand_m"])
        p50 = s.WAIT_P50[area][band]
        sf = clip(0.7 + stand / 400.0, 0.7, 1.6)
        if is_cab:
            p50 = 0.8 * p50 + 2.0
            sf = 1.0 + (sf - 1.0) / 2.0
        p50 *= sf * (1.0 + (0.08 if is_cab else 0.03) * rain)  # cabs surge harder in rain
        if area == "college" and 13 <= times[i].hour < 15:
            p50 *= 1.3  # classes end: queue at the gate
        avail = s.AVAILABILITY[area] * (s.NIGHT_AVAILABILITY if band == "night" else 1.0)
        avail -= min(0.2, 0.01 * rain) + min(0.2, 0.0004 * max(0.0, stand - 200.0)) * (0.5 if is_cab else 1.0)
        items.append(item)
        waits.append(round(p50 * float(rng.lognormal(0.0, WAIT_SIGMA)), 1))
        got.append(bool(rng.random() < clip(avail, 0.05, 0.98)))
    return frame(items, {"wait_min": waits, "got_ride": got}, seed)


# ---------------------------------------------------------------- safety
LABEL_NOISE = 0.06


def sim_safety(n: int, seed: int) -> pd.DataFrame:
    """Items for stops and short routes over the OSM grid; labels from the documented proxy (see
    04_notebooks/cleaning/build_safety_labels.py and 00_docs/safety_label_assumptions.md) + survey noise."""
    rng = _rng(seed)
    cells = lookups.neighbourhood_cells()
    grid = lookups.safety_grid()
    st = lookups.stops()
    if not cells or grid.empty:
        raise RuntimeError("safety simulation needs processed/safety_grid_pune.csv (D12)")
    police = lookups.police_points()
    enc = {"cells": cells, "police": police}
    centres = grid[["lat", "lon"]].to_numpy()
    times = random_times(rng, n, np.ones(24))
    items, labels = [], []
    for i in range(n):
        when = times[i].to_pydatetime()
        night = is_night("pune", when)
        if rng.random() < 0.35 and not st.empty:
            r = st.iloc[int(rng.integers(0, len(st)))]
            pts = [(float(r["lat"]), float(r["lon"]))]
            item: dict[str, Any] = {
                "city": "pune",
                "entity_type": "stop",
                "entity_id": str(r["stop_id"]),
                "polyline": None,
                "time": iso(times[i]),
            }
        else:
            la, lo = centres[int(rng.integers(0, len(centres)))]
            k = int(rng.integers(2, 7))
            steps = rng.normal(0, 0.003, (k, 2)).cumsum(axis=0)
            pts = [(round(float(la + d[0]), 5), round(float(lo + d[1]), 5)) for d in steps]
            item = {
                "city": "pune",
                "entity_type": "route",
                "entity_id": None,
                "polyline": [{"lat": p[0], "lon": p[1]} for p in pts],
                "time": iso(times[i]),
            }
        scores = [proxy_score(cell_aggregates(enc, la_, lo_), night) for la_, lo_ in pts]
        truth = 0.7 * sum(scores) / len(scores) + 0.3 * min(scores)
        items.append(item)
        labels.append(round(clip(truth + float(rng.normal(0.0, LABEL_NOISE)), 0.0, 1.0), 3))
    return frame(items, {"safety_label": labels}, seed)


# ---------------------------------------------------------------- ranker (route_choices, D16)
PERSONAS = {  # weights time, cost, safety, crowd, walk, on_time
    "student": (0.15, 0.40, 0.10, 0.10, 0.10, 0.15),
    "office": (0.35, 0.05, 0.10, 0.10, 0.05, 0.35),
    "night": (0.15, 0.10, 0.45, 0.05, 0.15, 0.10),
    "comfort": (0.15, 0.05, 0.10, 0.35, 0.25, 0.10),
}


def _persona(rng: np.random.Generator, hour: int, day: int) -> str:
    if hour >= 21 or hour < 6:
        p = [0.15, 0.1, 0.6, 0.15]
    elif 7 <= hour < 11 and day < 5:
        p = [0.35, 0.45, 0.05, 0.15]
    else:
        p = [0.35, 0.2, 0.1, 0.35]
    return str(rng.choice(list(PERSONAS), p=p))


def sim_ranker(n: int, seed: int) -> pd.DataFrame:
    """One row per candidate list (contract rank item) with the index of the journey the user picked."""
    from app.stubs.rank_stub import weighted_scores

    rng = _rng(seed)
    items, chosen = [], []
    for g in range(n):
        k = int(rng.integers(3, 7))
        hour = int(rng.choice(24, p=HOUR_W / HOUR_W.sum()))
        day = int(rng.integers(0, 7))
        base_time = float(rng.uniform(20, 90))
        cands = []
        for c in range(k):
            cheap = rng.random()
            cands.append(
                {
                    "journey_id": f"j_{g:05d}_{c}",
                    "time_min": round(
                        base_time * float(rng.uniform(0.8, 1.6)) * (1.15 if cheap > 0.6 else 1.0), 1
                    ),
                    "cost_inr": round(float(rng.uniform(10, 60) if cheap > 0.4 else rng.uniform(80, 420))),
                    "crowd_score": round(
                        float(clip(rng.beta(2, 2) + (0.2 if cheap > 0.6 else 0.0), 0, 1)), 2
                    ),
                    "safety_score": round(float(rng.uniform(0.35, 0.95)), 2),
                    "walk_m": round(float(rng.uniform(0, 1500))),
                    "p_on_time": round(float(rng.uniform(0.45, 0.98)), 2),
                }
            )
        w = dict(
            zip(
                ("time", "cost", "safety", "crowd", "walk", "on_time"),
                PERSONAS[_persona(rng, hour, day)],
                strict=True,
            )
        )
        scores = np.array(weighted_scores(cands, w)) + rng.gumbel(0.0, 0.04, k)
        items.append({"user_id": None, "candidates": cands, "context": {"hour": hour, "day": day}})
        chosen.append(int(np.argmax(scores)))
    return frame(items, {"chosen_index": chosen}, seed)


SIMULATORS: dict[str, tuple[Callable[[int, int], pd.DataFrame], int]] = {
    "crowd": (sim_crowd, 30000),
    "delay": (sim_delay, 30000),
    "eta": (sim_eta, 20000),
    "lastmile": (sim_lastmile, 20000),
    "safety": (sim_safety, 20000),
    "ranker": (sim_ranker, 8000),
}


def simulate(model: str, n: int | None = None, seed: int = 7) -> pd.DataFrame:
    fn, default_n = SIMULATORS[model]
    return fn(n or default_n, seed)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=sorted(SIMULATORS), action="append")
    ap.add_argument("--n", type=int)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args(argv)
    SIM_DIR.mkdir(parents=True, exist_ok=True)
    for model in args.model or sorted(SIMULATORS):
        df = simulate(model, args.n, args.seed)
        out = SIM_DIR / f"{model}_sim_{today()}.parquet"
        df.to_parquet(out, index=False)
        print(f"{model}: {len(df)} simulated rows -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
