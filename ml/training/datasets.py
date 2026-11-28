"""Training datasets per model: real cleaned rows when there are enough, else simulated (is_simulated = true).

    df, info = load_dataset("crowd")
    # df columns: item (contract input JSON), labels..., is_simulated, source

Real rows come from the cleaning outputs (processed/<name>_clean_<date>.parquet, newest file) and are turned
into contract input items here, with the same lookups the backend uses (GTFS timetable, weather, holidays).
Below MIN_REAL rows the simulator answers instead (Doc 1 §8 "If data is too thin"); never a silent mix.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from ml.training import lookups
from ml.training.paths import PROCESSED
from ml.training.simulate import SIM_DIR, iso, simulate

MIN_REAL = {"crowd": 500, "delay": 2000, "eta": 1000, "lastmile": 300, "safety": 200, "ranker": 1000}
LABELS = {
    "crowd": ["crowd_level", "load_pct"],
    "delay": ["delay_min"],
    "eta": ["actual_min", "ratio"],
    "lastmile": ["wait_min", "got_ride"],
    "safety": ["safety_label"],
    "ranker": ["chosen_index"],
}


def newest(name: str, folder: Path | None = None) -> Path | None:
    files = sorted((folder or PROCESSED).glob(f"{name}_*.parquet"))
    return files[-1] if files else None


def _read(name: str, folder: Path | None = None) -> pd.DataFrame:
    path = newest(name, folder)
    return pd.read_parquet(path) if path else pd.DataFrame()


def _weather(row_time: pd.Timestamp) -> dict[str, float]:
    w = lookups.weather_at(pd.Series([row_time])).iloc[0]
    return {"rain_mm": round(float(w["rain_mm"]), 1), "temp_c": round(float(w["temp_c"]), 1)}


def _holiday(row_time: pd.Timestamp) -> tuple[bool, str]:
    h = lookups.holiday_at(pd.Series([row_time])).iloc[0]
    return bool(h["is_holiday"]), str(h["event_flag"])


def _frame(items: list[dict[str, Any]], labels: dict[str, list[Any]], source: str) -> pd.DataFrame:
    df = pd.DataFrame({"item": [json.dumps(i, ensure_ascii=False) for i in items], **labels})
    df["is_simulated"] = False
    df["source"] = source
    return df


# ---------------------------------------------------------------- real rows -> contract items
def real_crowd(folder: Path | None = None) -> pd.DataFrame:
    """Feedback taps -> crowd items at the scheduled trip nearest the tap (same route, stop, service)."""
    fb = _read("crowd_feedback_clean", folder)
    if fb.empty:
        return pd.DataFrame()
    tt = lookups.timetable()
    items, levels, loads = [], [], []
    for r in fb.itertuples():
        t: pd.Timestamp = r.time
        svc = {5: "SA", 6: "SU"}.get(t.weekday(), "WK")
        cand = tt[(tt["route_id"] == r.route_id) & (tt["stop_id"] == r.stop_id) & (tt["service_id"] == svc)]
        if cand.empty:
            continue
        minute = t.hour * 60 + t.minute
        best = cand.iloc[int((cand["dep_min"] - minute).abs().to_numpy().argmin())]
        dep = t.normalize() + pd.Timedelta(minutes=float(best["dep_min"]))
        hol, flag = _holiday(t)
        items.append(
            {
                "city": r.city,
                "route_id": r.route_id,
                "trip_id": str(best["trip_id"]),
                "stop_id": r.stop_id,
                "stop_sequence": int(best["stop_sequence"]),
                "stops_total": int(best["stops_total"]),
                "departure_time": iso(dep),
                "prev_bus_gap_min": float(best["prev_gap_min"]),
                "next_bus_gap_min": float(best["next_gap_min"]),
                "live_delay_min": 0.0,
                "bus_type": "standard",
                "weather": _weather(t),
                "is_holiday": hol,
                "event_flag": flag,
            }
        )
        levels.append(r.crowd_level)
        loads.append(float(r.load_pct))
    return _frame(items, {"crowd_level": levels, "load_pct": loads}, "crowd_feedback_clean")


def real_delay(folder: Path | None = None, pairs_per_trip: int = 5) -> pd.DataFrame:
    """Observed stop delays -> legs from the first observed stop of a trip-day to later observed stops; the
    label is the arrival delay at the leg's to_stop."""
    lf = _read("live_feed_clean", folder)
    if lf.empty:
        return pd.DataFrame()
    items, delays = [], []
    for _, g in lf.sort_values("stop_sequence").groupby(["trip_id", "service_date"]):
        if len(g) < 2:
            continue
        a = g.iloc[0]
        for _, b in g.iloc[1 : 1 + pairs_per_trip].iterrows():
            hol, _ = _holiday(a["scheduled"])
            items.append(
                {
                    "city": a["city"],
                    "mode": a["mode"],
                    "route_id": a["route_id"],
                    "trip_id": a["trip_id"],
                    "from_stop_id": a["stop_id"],
                    "to_stop_id": b["stop_id"],
                    "scheduled_departure": iso(a["scheduled"]),
                    "scheduled_travel_min": round((b["scheduled"] - a["scheduled"]).total_seconds() / 60, 1),
                    "slack_min": 10.0,
                    "weather": _weather(a["scheduled"]),
                    "is_holiday": hol,
                }
            )
            delays.append(float(b["delay_min"]))
    return _frame(items, {"delay_min": delays}, "live_feed_clean")


def real_eta(folder: Path | None = None) -> pd.DataFrame:
    from ml.training.features.specs import eta_base_min

    trips = _read("eta_trips_clean", folder)
    if trips.empty:
        return pd.DataFrame()
    items, actual, ratio = [], [], []
    for r in trips.itertuples():
        item = {
            "city": r.city,
            "vehicle": r.vehicle,
            "origin": {"lat": r.origin_lat, "lon": r.origin_lon},
            "destination": {"lat": r.dest_lat, "lon": r.dest_lon},
            "departure_time": iso(r.start_time),
            "distance_km": float(r.distance_km),
            "api_eta_min": float(r.api_eta_min),
            "weather": _weather(r.start_time),
            "is_holiday": _holiday(r.start_time)[0],
        }
        items.append(item)
        actual.append(float(r.actual_min))
        ratio.append(float(r.actual_min) / eta_base_min(item))
    return _frame(items, {"actual_min": actual, "ratio": ratio}, "eta_trips_clean")


def real_lastmile(folder: Path | None = None) -> pd.DataFrame:
    sv = _read("lastmile_survey_clean", folder)
    if sv.empty:
        return pd.DataFrame()
    items = [
        {
            "city": r.city,
            "point": {"lat": float(r.lat), "lon": float(r.lon)},
            "mode": r.vehicle,
            "time": iso(r.time),
            "nearest_auto_stand_m": float(r.nearest_auto_stand_m),
            "weather": _weather(r.time),
            "is_holiday": _holiday(r.time)[0],
        }
        for r in sv.itertuples()
    ]
    return _frame(
        items,
        {"wait_min": sv["wait_min"].astype(float).tolist(), "got_ride": sv["got_ride"].astype(bool).tolist()},
        "lastmile_survey_clean",
    )


def real_safety(folder: Path | None = None) -> pd.DataFrame:
    lb = _read("safety_labels_clean", folder)
    if lb.empty:
        return pd.DataFrame()
    lb = lb[~lb["is_simulated"].astype(bool)]  # proxy labels are simulated: the simulator handles them
    items = [
        {
            "city": r.city,
            "entity_type": "route",
            "entity_id": None,
            # one survey point as a two-point route: the contract needs >= 2 points, features are the same
            "polyline": [{"lat": float(r.lat), "lon": float(r.lon)}] * 2,
            "time": iso(r.time),
        }
        for r in lb.itertuples()
    ]
    return _frame(items, {"safety_label": lb["label"].astype(float).tolist()}, "safety_labels_clean")


def real_ranker(folder: Path | None = None) -> pd.DataFrame:
    """D16 route_choices hold the chosen journey and the weights, not the other candidates' numbers, so a
    learning-to-rank set cannot be built from them yet (Needs from user: log candidate lists)."""
    return pd.DataFrame()


REAL = {
    "crowd": real_crowd,
    "delay": real_delay,
    "eta": real_eta,
    "lastmile": real_lastmile,
    "safety": real_safety,
    "ranker": real_ranker,
}


def load_dataset(
    model: str,
    n_sim: int | None = None,
    seed: int = 7,
    use_cached_sim: bool = True,
    folder: Path | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    real = REAL[model](folder)
    if len(real) >= MIN_REAL[model]:
        return real, {"is_simulated": False, "n_real": len(real), "source": str(real["source"].iloc[0])}
    cached = newest(f"{model}_sim", SIM_DIR) if use_cached_sim and n_sim is None else None
    df = pd.read_parquet(cached) if cached else simulate(model, n_sim, seed)
    return df, {
        "is_simulated": True,
        "n_real": len(real),
        "source": cached.name if cached else f"simulate.py seed={seed}",
        "reason": f"{len(real)} real rows < {MIN_REAL[model]} needed",
    }
