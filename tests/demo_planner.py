"""Fixed candidate journeys for the acceptance demo, built from tests/fixtures/demo_gtfs (FIXTURE-ONLY data).

A stand-in for the route planner (Agent 3) so the orchestrator runs on fixed data without OTP:
  j_001  walk -> Bus PUN:125 (first trip after the walk, next 3 departures as alternatives) -> walk to COEP
  j_002  auto -> Metro L3F (fixture line, Balewadi Stadium -> Civil Court) -> walk to COEP
  j_003  direct auto, j_004 direct cab
Walk and road distances are the straight line x ROAD_FACTOR (1.3, as expected.json), walks at 80 m/min, road
minutes from the traffic fallback table. Fares come later from the fare stub with the demo fare table
(conftest demo_fares): bus Rs 35, Metro + auto about Rs 120.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Any

from app.clients.traffic_client import fallback_eta_min
from app.data.reference import StaticReferenceData
from app.schemas.agents import RoutePlannerInput, RoutePlannerOutput
from app.schemas.journey import Journey, Leg
from app.utils.geo import haversine_m
from app.utils.time import IST
from tests.conftest import DEMO_GTFS

ROAD_FACTOR = 1.3
WALK_M_PER_MIN = 80.0
TRANSFER_MIN = 2
EXPECTED: dict[str, Any] = json.loads((DEMO_GTFS / "expected.json").read_text(encoding="utf-8"))
ORIGIN = (EXPECTED["origin"]["lat"], EXPECTED["origin"]["lon"])
DEST = (EXPECTED["destination"]["lat"], EXPECTED["destination"]["lon"])
NOW = datetime.fromisoformat(EXPECTED["now"])


def _rows(name: str) -> list[dict[str, str]]:
    with (DEMO_GTFS / name).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


@lru_cache(maxsize=1)
def stops() -> dict[str, tuple[str, float, float]]:
    return {
        r["stop_id"]: (r["stop_name"], float(r["stop_lat"]), float(r["stop_lon"])) for r in _rows("stops.txt")
    }


@lru_cache(maxsize=1)
def stop_times() -> dict[str, list[dict[str, str]]]:
    by_trip: dict[str, list[dict[str, str]]] = {}
    for r in _rows("stop_times.txt"):
        by_trip.setdefault(r["trip_id"], []).append(r)
    return by_trip


def _at(day: datetime, hhmmss: str) -> datetime:
    h, m, s = (int(x) for x in hhmmss.split(":"))
    return datetime(day.year, day.month, day.day, tzinfo=IST) + timedelta(hours=h, minutes=m, seconds=s)


def trips_between(route: str, board: str, alight: str, after: datetime) -> list[dict[str, Any]]:
    """Trips of a route leaving `board` at or after `after` and reaching `alight`, ascending."""
    out = []
    for trip_id, sts in stop_times().items():
        if not trip_id.startswith(f"{route}_"):
            continue
        by_stop = {s["stop_id"]: s for s in sts}
        if board not in by_stop or alight not in by_stop:
            continue
        b, a = by_stop[board], by_stop[alight]
        if int(a["stop_sequence"]) <= int(b["stop_sequence"]):
            continue
        dep = _at(after, b["departure_time"])
        if dep < after:
            continue
        out.append(
            {
                "trip_id": f"PUN:{trip_id}",
                "depart": dep,
                "arrive": _at(after, a["arrival_time"]),
                "km": float(a["shape_dist_traveled"]) - float(b["shape_dist_traveled"]),
                "seq": int(b["stop_sequence"]),
                "total": len(sts),
            }
        )
    return sorted(out, key=lambda t: t["depart"])


def _stop(stop_id: str) -> dict[str, Any]:
    name, lat, lon = stops()[stop_id]
    return {"stop_id": f"PUN:{stop_id}", "stop_name": name, "lat": lat, "lon": lon}


def _point(p: tuple[float, float], name: str) -> dict[str, Any]:
    return {"name": name, "lat": p[0], "lon": p[1]}


def _road_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    return round(haversine_m(*a, *b) * ROAD_FACTOR)


def _walk(leg_id: str, a: dict[str, Any], b: dict[str, Any], start: datetime) -> dict[str, Any]:
    dist = _road_m((a["lat"], a["lon"]), (b["lat"], b["lon"]))
    return {
        "leg_id": leg_id,
        "mode": "walk",
        "from": a,
        "to": b,
        "depart": start,
        "arrive": start + timedelta(minutes=round(dist / WALK_M_PER_MIN, 1)),
        "distance_m": dist,
        "polyline": [{"lat": a["lat"], "lon": a["lon"]}, {"lat": b["lat"], "lon": b["lon"]}],
    }


def _road(leg_id: str, mode: str, a: dict[str, Any], b: dict[str, Any], start: datetime) -> dict[str, Any]:
    dist = _road_m((a["lat"], a["lon"]), (b["lat"], b["lon"]))
    minutes = fallback_eta_min(mode, "pune", dist / 1000, start)
    return {
        "leg_id": leg_id,
        "mode": mode,
        "from": a,
        "to": b,
        "depart": start,
        "arrive": start + timedelta(minutes=minutes),
        "distance_m": dist,
        "polyline": [{"lat": a["lat"], "lon": a["lon"]}, {"lat": b["lat"], "lon": b["lon"]}],
    }


def _transit(
    leg_id: str, mode: str, route: str, short: str, board: str, alight: str, trips: list[dict[str, Any]]
) -> dict[str, Any]:
    t = trips[0]
    return {
        "leg_id": leg_id,
        "mode": mode,
        "route_id": f"PUN:{route}",
        "trip_id": t["trip_id"],
        "route_short_name": short,
        "from": _stop(board),
        "to": _stop(alight),
        "depart": t["depart"],
        "arrive": t["arrive"],
        "distance_m": round(t["km"] * 1000),
        "stop_sequence": t["seq"],
        "stops_total": t["total"],
        "alternatives": [
            {"trip_id": x["trip_id"], "depart": x["depart"], "arrive": x["arrive"]} for x in trips[:4]
        ],
    }


def _journey(jid: str, legs: list[dict[str, Any]]) -> Journey:
    parsed = [Leg.model_validate(leg) for leg in legs]
    transit = sum(1 for leg in parsed if leg.mode in ("bus", "metro", "train"))
    total = (parsed[-1].arrive - parsed[0].depart).total_seconds() / 60
    return Journey(
        journey_id=jid,
        city="pune",
        legs=parsed,
        transfers=max(0, transit - 1),
        scheduled_total_min=round(total, 1),
    )


def demo_candidates(depart_after: datetime = NOW) -> list[Journey]:
    origin, dest = _point(ORIGIN, "Hinjewadi Phase 1"), _point(DEST, "COEP")
    bus_cfg = EXPECTED["bus"]
    board, alight = bus_cfg["board_stop_id"].split(":")[1], bus_cfg["alight_stop_id"].split(":")[1]

    walk1 = _walk("l1", origin, _stop(board), depart_after)
    bus_trips = trips_between("125", board, alight, walk1["arrive"])
    bus = _transit("l2", "bus", "125", "125", board, alight, bus_trips)
    walk2 = _walk("l3", _stop(alight), dest, bus["arrive"])

    station = EXPECTED["metro_auto"]["auto_to_stop_id"].split(":")[1]
    end = EXPECTED["metro_auto"]["metro_to_stop_id"].split(":")[1]
    auto = _road("l1", "auto", origin, _stop(station), depart_after)
    metro_trips = trips_between("L3F", station, end, auto["arrive"] + timedelta(minutes=TRANSFER_MIN))
    metro = _transit("l2", "metro", "L3F", "L3F", station, end, metro_trips)
    walk3 = _walk("l3", _stop(end), dest, metro["arrive"])

    return [
        _journey("j_001", [walk1, bus, walk2]),
        _journey("j_002", [auto, metro, walk3]),
        _journey("j_003", [_road("l1", "auto", origin, dest, depart_after)]),
        _journey("j_004", [_road("l1", "cab", origin, dest, depart_after)]),
    ]


async def demo_planner(inp: RoutePlannerInput) -> RoutePlannerOutput:
    return RoutePlannerOutput(
        candidates=demo_candidates(inp.depart_after), engine="demo-fixture", engine_version="demo_gtfs"
    )


def demo_reference() -> StaticReferenceData:
    return StaticReferenceData(stops={f"PUN:{k}": (v[1], v[2]) for k, v in stops().items()})


async def no_weather(pairs: Any, cache: Any) -> dict[Any, Any]:
    return {}


DEMO_WEIGHTS = {"time": 0.2, "cost": 0.25, "safety": 0.1, "crowd": 0.15, "walk": 0.2, "on_time": 0.1}


def demo_form_request(
    request_id: str = "r_demo01", language: str = "en", **constraints: Any
) -> dict[str, Any]:
    """The acceptance demo as input_type form: Rs 100, COEP by 9 AM; low walking is a soft wish (weight)."""
    c: dict[str, Any] = {"max_cost_inr": EXPECTED["budget_inr"], "arrive_by": "2026-11-12T09:00:00+05:30"}
    c.update(constraints)
    return {
        "request_id": request_id,
        "input_type": "form",
        "language_hint": language,
        "user_location": {"lat": ORIGIN[0], "lon": ORIGIN[1]},
        "now": EXPECTED["now"],
        "ui_overrides": {"weights": DEMO_WEIGHTS, "night_mode": False},
        "form": {
            "origin": EXPECTED["origin"],
            "destination": EXPECTED["destination"],
            "depart_after": EXPECTED["now"],
            "constraints": c,
        },
    }
