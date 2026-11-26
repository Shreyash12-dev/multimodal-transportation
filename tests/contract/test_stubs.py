"""Every stub against contracts/models (Doc 2 §9 "contract tests").

For each model: 50 seeded random valid inputs -> outputs valid against <model>.output.json, one per
input in the same order, deterministic, independent of batching, and fast (< 5 ms for 30 items).
"""

from __future__ import annotations

import copy
import json
import random
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from app.stubs import RULES_VERSIONS, STUBS
from app.utils.sunset import CITY_CENTERS
from app.utils.time import IST
from tests.conftest import ROOT

MODELS_DIR = ROOT / "contracts" / "models"
PREFIX = {"pune": "PUN", "mumbai": "MUM", "nashik": "NSK"}
N_RANDOM = 50


def validator(model: str, direction: str) -> Draft202012Validator:
    schema = json.loads((MODELS_DIR / f"{model}.{direction}.json").read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


# ---------------------------------------------------------------- random valid inputs
def _time(rng: random.Random) -> str:
    minute = rng.randrange(24 * 60)
    return datetime(2026, 11, rng.randint(1, 28), minute // 60, minute % 60, tzinfo=IST).isoformat()


def _weather(rng: random.Random) -> dict[str, float]:
    rain = rng.uniform(0, 40) if rng.random() < 0.3 else 0.0
    return {"rain_mm": round(rain, 1), "temp_c": round(rng.uniform(12, 42), 1)}


def _point(rng: random.Random, city: str) -> dict[str, float]:
    lat, lon = CITY_CENTERS[city]
    return {"lat": round(lat + rng.uniform(-0.1, 0.1), 5), "lon": round(lon + rng.uniform(-0.1, 0.1), 5)}


def _city(rng: random.Random) -> tuple[str, str]:
    city = rng.choice(list(PREFIX))
    return city, PREFIX[city]


def gen_crowd(rng: random.Random) -> dict[str, Any]:
    city, p = _city(rng)
    total = rng.randint(1, 60)
    route = rng.randint(1, 400)
    return {
        "city": city, "route_id": f"{p}:{route}", "trip_id": f"{p}:{route}_{rng.randint(500, 2300):04d}_01",
        "stop_id": f"{p}:S_{rng.randint(1, 9999)}", "stop_sequence": rng.randint(0, total),
        "stops_total": total,
        "departure_time": _time(rng), "prev_bus_gap_min": round(rng.uniform(0, 60), 1),
        "next_bus_gap_min": round(rng.uniform(0, 60), 1), "live_delay_min": round(rng.uniform(-5, 30), 1),
        "bus_type": rng.choice(["standard", "ac", "electric", "midi"]), "weather": _weather(rng),
        "is_holiday": rng.random() < 0.1,
        "event_flag": rng.choice(["none", "none", "festival", "cricket_match"]),
    }  # fmt: skip


def gen_delay(rng: random.Random) -> dict[str, Any]:
    city, p = _city(rng)
    route = rng.randint(1, 400)
    return {
        "city": city, "mode": rng.choice(["bus", "metro", "train"]), "route_id": f"{p}:{route}",
        "trip_id": f"{p}:{route}_0800_01", "from_stop_id": f"{p}:S_{rng.randint(1, 999)}",
        "to_stop_id": f"{p}:S_{rng.randint(1, 999)}", "scheduled_departure": _time(rng),
        "scheduled_travel_min": round(rng.uniform(1, 120), 1), "slack_min": round(rng.uniform(-30, 90), 1),
        "weather": _weather(rng), "is_holiday": rng.random() < 0.1,
    }  # fmt: skip


def gen_eta(rng: random.Random) -> dict[str, Any]:
    city, _ = _city(rng)
    return {
        "city": city, "vehicle": rng.choice(["auto", "cab"]), "origin": _point(rng, city),
        "destination": _point(rng, city), "departure_time": _time(rng),
        "distance_km": round(rng.uniform(0.2, 40), 2),
        "api_eta_min": 0 if rng.random() < 0.15 else round(rng.uniform(2, 120), 1),
        "weather": _weather(rng), "is_holiday": rng.random() < 0.1,
    }  # fmt: skip


def gen_safety(rng: random.Random) -> dict[str, Any]:
    city, p = _city(rng)
    if rng.random() < 0.5:
        return {"city": city, "entity_type": "stop", "entity_id": f"{p}:S_{rng.randint(1, 9999)}",
                "polyline": None, "time": _time(rng)}  # fmt: skip
    return {"city": city, "entity_type": "route", "entity_id": None,
            "polyline": [_point(rng, city) for _ in range(rng.randint(2, 20))],
            "time": _time(rng)}  # fmt: skip


def gen_lastmile(rng: random.Random) -> dict[str, Any]:
    city, _ = _city(rng)
    return {
        "city": city, "point": _point(rng, city), "mode": rng.choice(["auto", "cab"]), "time": _time(rng),
        "nearest_auto_stand_m": round(rng.uniform(0, 2000), 1), "weather": _weather(rng),
        "is_holiday": rng.random() < 0.1,
    }  # fmt: skip


def gen_fare(rng: random.Random) -> dict[str, Any]:
    city, p = _city(rng)
    mode = rng.choice(["bus", "metro", "train", "auto", "cab"])
    transit = mode in ("bus", "metro", "train")
    return {
        "city": city, "mode": mode, "distance_km": round(rng.uniform(0, 60), 2), "time": _time(rng),
        "from_stop_id": f"{p}:S_{rng.randint(1, 999)}" if transit else None,
        "to_stop_id": f"{p}:S_{rng.randint(1, 999)}" if transit else None,
        "wait_min": None if transit else round(rng.uniform(0, 25), 1),
    }  # fmt: skip


def _weights(rng: random.Random) -> dict[str, float]:
    raw = [rng.random() for _ in range(6)]
    vals = [round(v / sum(raw), 4) for v in raw]
    vals[-1] = round(1 - sum(vals[:-1]), 4)
    return dict(zip(("time", "cost", "safety", "crowd", "walk", "on_time"), vals, strict=True))


def gen_rank(rng: random.Random) -> dict[str, Any]:
    item: dict[str, Any] = {
        "user_id": rng.choice([None, "u_102"]),
        "candidates": [
            {"journey_id": f"j_{i:03d}", "time_min": round(rng.uniform(10, 120), 1),
             "cost_inr": round(rng.uniform(0, 500)), "crowd_score": round(rng.random(), 2),
             "safety_score": round(rng.random(), 2), "walk_m": round(rng.uniform(0, 2000)),
             "p_on_time": round(rng.random(), 2)}
            for i in range(rng.randint(1, 12))
        ],
        "context": {"hour": rng.randint(0, 23), "day": rng.randint(0, 6)},
    }  # fmt: skip
    if rng.random() < 0.5:
        item["weights"] = _weights(rng)
    return item


GENERATORS: dict[str, Callable[[random.Random], dict[str, Any]]] = {
    "crowd": gen_crowd, "delay": gen_delay, "eta": gen_eta, "safety": gen_safety,
    "lastmile": gen_lastmile, "fare": gen_fare, "rank": gen_rank,
}  # fmt: skip


def random_items(model: str, n: int = N_RANDOM, seed: int = 20261110) -> list[dict[str, Any]]:
    rng = random.Random(f"{seed}-{model}")
    return [GENERATORS[model](rng) for _ in range(n)]


# ---------------------------------------------------------------- tests
def test_every_model_has_a_stub_and_generator() -> None:
    assert set(STUBS) == set(GENERATORS) == set(RULES_VERSIONS)


@pytest.mark.parametrize("model", sorted(STUBS))
def test_random_inputs_are_valid(model: str) -> None:
    errors = list(validator(model, "input").iter_errors({"items": random_items(model)}))
    assert errors == [], errors[0].message if errors else ""


@pytest.mark.parametrize("model", sorted(STUBS))
def test_stub_outputs_valid_and_aligned(model: str) -> None:
    items = random_items(model)
    out = STUBS[model](items)
    assert len(out) == len(items)
    errors = list(validator(model, "output").iter_errors({"items": out}))
    assert errors == [], f"{errors[0].json_path}: {errors[0].message}" if errors else ""
    assert {o["model_version"] for o in out} == {RULES_VERSIONS[model]}


@pytest.mark.parametrize("model", sorted(STUBS))
def test_stub_is_deterministic_and_batch_independent(model: str) -> None:
    items = random_items(model)
    first = STUBS[model](copy.deepcopy(items))
    assert STUBS[model](copy.deepcopy(items)) == first
    assert [STUBS[model]([it])[0] for it in items] == first  # batching never changes an item's answer
    assert items == random_items(model)  # inputs are not mutated


@pytest.mark.parametrize("model", sorted(STUBS))
def test_stub_doc_example_valid(model: str) -> None:
    items = json.loads((ROOT / "tests" / "fixtures" / "models" / f"{model}.input.json").read_text("utf-8"))[
        "items"
    ]
    out = STUBS[model](items)
    assert list(validator(model, "output").iter_errors({"items": out})) == []


@pytest.mark.parametrize("model", sorted(STUBS))
def test_stub_latency_30_items(model: str) -> None:
    items = random_items(model, 30)
    STUBS[model](items)  # warm caches (CSV tables)
    best = min(_timed(STUBS[model], items) for _ in range(5))
    assert best < 5.0, f"{model}: {best:.2f} ms for 30 items"


def _timed(fn: Callable[[list[dict[str, Any]]], Any], items: list[dict[str, Any]]) -> float:
    start = time.perf_counter()
    fn(items)
    return (time.perf_counter() - start) * 1000
