"""Behaviour of the rule-based stubs (the documented rules, not just the format)."""

from __future__ import annotations

import copy
from datetime import date, datetime
from typing import Any

import pytest

from app.stubs import (
    _common,
    crowd_stub,
    delay_stub,
    eta_stub,
    fare_stub,
    lastmile_stub,
    rank_stub,
    safety_stub,
)
from app.utils.sunset import city_sun_times, is_night
from app.utils.time import IST
from tests.conftest import load_fixture

TUE = "2026-11-10"  # a Tuesday
SUN = "2026-11-08"


def model_item(model: str, **over: Any) -> dict[str, Any]:
    item: dict[str, Any] = copy.deepcopy(load_fixture(f"models/{model}.input.json")["items"][0])
    item.update(over)
    return item


# ---------------------------------------------------------------- shared helpers
@pytest.mark.parametrize(
    ("when", "band"),
    [
        (f"{TUE}T08:45:00+05:30", "peak"),
        (f"{TUE}T07:30:00+05:30", "shoulder"),
        (f"{TUE}T13:00:00+05:30", "offpeak"),
        (f"{TUE}T23:15:00+05:30", "night"),
        (f"{TUE}T04:00:00+05:30", "night"),
        (f"{SUN}T08:45:00+05:30", "offpeak"),
        ("2026-11-07T08:45:00+05:30", "shoulder"),  # Saturday
    ],
)
def test_hour_band_pune(when: str, band: str) -> None:
    assert _common.hour_band("pune", _common.parse_time(when)) == band


def test_hour_band_holiday_and_city_windows() -> None:
    t = _common.parse_time(f"{TUE}T08:45:00+05:30")
    assert _common.hour_band("pune", t, is_holiday=True) == "offpeak"
    assert _common.hour_band("mumbai", _common.parse_time(f"{TUE}T07:40:00+05:30")) == "peak"
    assert _common.hour_band("nashik", _common.parse_time(f"{TUE}T08:00:00+05:30")) == "shoulder"


def test_sunset_pune_november() -> None:
    rise, sett = city_sun_times("pune", date(2026, 11, 10))
    assert (rise.hour, sett.hour) == (6, 17)
    assert 30 <= rise.minute <= 50 and 50 <= sett.minute <= 59
    assert is_night("pune", datetime(2026, 11, 10, 19, 0, tzinfo=IST))
    assert not is_night("pune", datetime(2026, 11, 10, 12, 0, tzinfo=IST))
    assert is_night("pune", datetime(2026, 11, 10, 5, 0, tzinfo=IST))


# ---------------------------------------------------------------- crowd
def test_crowd_levels_and_seat_chance() -> None:
    assert crowd_stub.level_for(44) == "Low" and crowd_stub.level_for(45) == "Medium"
    assert crowd_stub.level_for(79) == "Medium" and crowd_stub.level_for(80) == "High"
    seats = [crowd_stub.seat_chance_for(x) for x in range(0, 101, 10)]
    assert seats == sorted(seats, reverse=True) and seats[0] <= 0.95 and seats[-1] >= 0.02


def _load(**over: Any) -> float:
    out: float = crowd_stub.predict([model_item("crowd", **over)])[0]["load_pct"]
    return out


def test_crowd_rules_move_load_the_right_way() -> None:
    base = {"prev_bus_gap_min": 8, "live_delay_min": 0, "stop_sequence": 3}
    peak = _load(departure_time=f"{TUE}T08:45:00+05:30", **base)
    off = _load(departure_time=f"{TUE}T13:00:00+05:30", **base)
    night = _load(departure_time=f"{TUE}T23:00:00+05:30", **base)
    assert peak > off > night
    t = f"{TUE}T13:00:00+05:30"
    assert _load(departure_time=t, **{**base, "prev_bus_gap_min": 25}) > off  # longer gap, fuller bus
    assert _load(departure_time=t, **{**base, "stop_sequence": 15}) > off  # mid-route is fuller
    assert _load(departure_time=t, weather={"rain_mm": 10, "temp_c": 24}, **base) > off
    assert _load(departure_time=t, is_holiday=True, **base) < off
    assert _load(departure_time=t, event_flag="festival", **base) > off


def test_crowd_stop_type_popularity(monkeypatch: pytest.MonkeyPatch) -> None:
    base = {"departure_time": f"{TUE}T13:00:00+05:30", "prev_bus_gap_min": 8, "stop_sequence": 3}
    plain = crowd_stub.predict([model_item("crowd", **base)])[0]
    monkeypatch.setattr(crowd_stub, "_stop_types", lambda: {"PUN:S_2231": "it_park"})
    busy = crowd_stub.predict([model_item("crowd", **base)])[0]
    assert busy["load_pct"] > plain["load_pct"]
    assert 0.5 <= plain["confidence"] <= 0.7 and 0.5 <= busy["confidence"] <= 0.7
    assert busy["confidence"] >= plain["confidence"]


# ---------------------------------------------------------------- delay
def test_delay_p_on_time_grows_with_slack() -> None:
    probs = [
        delay_stub.predict([model_item("delay", slack_min=s)])[0]["p_on_time"] for s in (-5, 0, 3, 8, 15, 40)
    ]
    assert probs == sorted(probs)
    assert probs[0] == probs[1] == 0.02 and probs[-1] == 0.98


def test_delay_lognormal_quantiles() -> None:
    assert delay_stub.p_within(5.0, 5.0, 12.0) == pytest.approx(0.5, abs=1e-9)
    assert delay_stub.p_within(12.0, 5.0, 12.0) == pytest.approx(0.9, abs=1e-9)


def test_delay_buffers_by_mode_rain_and_hour() -> None:
    peak, off = f"{TUE}T08:45:00+05:30", f"{TUE}T13:00:00+05:30"
    dry = {"rain_mm": 0.0, "temp_c": 27}
    bus = delay_stub.predict([model_item("delay", scheduled_departure=peak, weather=dry)])[0]
    metro = delay_stub.predict([model_item("delay", mode="metro", scheduled_departure=peak, weather=dry)])[0]
    bus_off = delay_stub.predict([model_item("delay", scheduled_departure=off, weather=dry)])[0]
    wet = delay_stub.predict(
        [model_item("delay", scheduled_departure=peak, weather={"rain_mm": 10, "temp_c": 24})]
    )[0]
    assert metro["delay_p50_min"] < bus["delay_p50_min"]
    assert bus_off["delay_p50_min"] < bus["delay_p50_min"]
    assert wet["delay_p50_min"] > bus["delay_p50_min"] and wet["p_on_time"] < bus["p_on_time"]
    assert all(o["delay_p90_min"] >= o["delay_p50_min"] for o in (bus, metro, bus_off, wet))


# ---------------------------------------------------------------- eta
def test_eta_peak_multiplier_and_p90_ratio() -> None:
    dry, wet = {"rain_mm": 0.0, "temp_c": 27}, {"rain_mm": 5.0, "temp_c": 24}
    peak = eta_stub.predict([model_item("eta", weather=dry)])[0]  # 08:45 Tuesday
    assert peak["eta_p50_min"] == pytest.approx(41 * 1.12, abs=0.05)
    assert peak["eta_p90_min"] == pytest.approx(peak["eta_p50_min"] * 1.3, abs=0.1)
    rain = eta_stub.predict([model_item("eta", weather=wet)])[0]
    assert rain["eta_p90_min"] == pytest.approx(rain["eta_p50_min"] * 1.4, abs=0.1)
    off = eta_stub.predict([model_item("eta", departure_time=f"{TUE}T13:00:00+05:30", weather=dry)])[0]
    assert off["eta_p50_min"] == 41.0


def test_eta_without_api_uses_distance() -> None:
    out = eta_stub.predict([model_item("eta", api_eta_min=0, departure_time=f"{TUE}T13:00:00+05:30")])[0]
    assert out["eta_p50_min"] == pytest.approx(17.4 / 20.0 * 60, abs=0.1)


# ---------------------------------------------------------------- safety
def test_safety_defaults_and_night() -> None:
    day = safety_stub.predict([model_item("safety", time=f"{TUE}T12:00:00+05:30")])[0]
    night = safety_stub.predict([model_item("safety", time=f"{TUE}T22:30:00+05:30")])[0]
    assert day["factors"] == {"lighting": 0.6, "activity": 0.6, "police_distance": 0.6, "user_reports": 0.6}
    assert day["safety_score"] == pytest.approx(0.6)
    assert night["safety_score"] < day["safety_score"]
    assert night["factors"]["activity"] < day["factors"]["activity"]


def test_safety_uses_precomputed_features(monkeypatch: pytest.MonkeyPatch) -> None:
    feats = {"PUN:S_2231": {"lighting": 0.9, "police_distance": 0.95}}
    monkeypatch.setattr(safety_stub, "_features", lambda: feats)
    out = safety_stub.predict([model_item("safety", time=f"{TUE}T22:30:00+05:30")])[0]
    assert out["factors"]["lighting"] == 0.9 and out["factors"]["user_reports"] == 0.6
    route = {"entity_type": "route", "entity_id": None, "polyline": [{"lat": 18.59, "lon": 73.74}] * 3}
    assert safety_stub.predict([model_item("safety", **route)])[0]["factors"]["lighting"] == 0.6


# ---------------------------------------------------------------- last mile
def test_lastmile_rules() -> None:
    peak = lastmile_stub.predict([model_item("lastmile")])[0]
    night = lastmile_stub.predict([model_item("lastmile", time=f"{TUE}T23:30:00+05:30")])[0]
    far = lastmile_stub.predict([model_item("lastmile", nearest_auto_stand_m=900)])[0]
    rain = lastmile_stub.predict([model_item("lastmile", weather={"rain_mm": 10, "temp_c": 24})])[0]
    assert (
        night["wait_p50_min"] > peak["wait_p50_min"]
        and night["availability_prob"] < peak["availability_prob"]
    )
    assert far["wait_p50_min"] > peak["wait_p50_min"] and far["availability_prob"] < peak["availability_prob"]
    assert rain["wait_p50_min"] > peak["wait_p50_min"]
    assert peak["wait_p90_min"] == pytest.approx(peak["wait_p50_min"] * 2.3, abs=0.1)


def test_lastmile_area_type(monkeypatch: pytest.MonkeyPatch) -> None:
    item = model_item("lastmile")
    cell = _common.grid_cell(item["point"]["lat"], item["point"]["lon"])
    residential = lastmile_stub.predict([item])[0]
    monkeypatch.setattr(lastmile_stub, "_area_types", lambda: {cell: "station"})
    station = lastmile_stub.predict([item])[0]
    assert station["wait_p50_min"] < residential["wait_p50_min"]
    assert station["availability_prob"] > residential["availability_prob"]


# ---------------------------------------------------------------- fare
# Fare tests use the fixture-only demo fare table (tests/fixtures/demo_gtfs/fare_rules.csv) so they do not
# change when the D4 table in processed/fare_rules.csv is updated.
def fare(**over: Any) -> dict[str, Any]:
    base = {"city": "pune", "mode": "bus", "distance_km": 18.6, "time": f"{TUE}T07:50:00+05:30",
            "from_stop_id": "PUN:S_2231", "to_stop_id": "PUN:S_3302", "wait_min": None}  # fmt: skip
    out: dict[str, Any] = fare_stub.predict([{**base, **over}])[0]
    return out


@pytest.mark.usefixtures("demo_fares")
def test_fare_transit_slabs() -> None:
    demo_bus = fare()
    assert demo_bus["fare_inr"] == 35 and demo_bus["is_estimate"] is False  # acceptance demo: bus ~Rs 35
    assert demo_bus["breakdown"] == {"base": 35, "distance": 0, "night_surcharge": 0}
    assert fare(distance_km=1.0)["fare_inr"] == 10
    assert fare(distance_km=500)["fare_inr"] == 50  # last slab covers longer trips
    assert fare(mode="metro", distance_km=10)["fare_inr"] == 25
    assert (
        fare(city="mumbai", mode="train", distance_km=8, from_stop_id="MUM:S_1", to_stop_id="MUM:S_2")[
            "fare_inr"
        ]
        == 5
    )


@pytest.mark.usefixtures("demo_fares")
def test_fare_auto_meter_min_and_night() -> None:
    road = {"mode": "auto", "from_stop_id": None, "to_stop_id": None, "wait_min": 3}
    short = fare(distance_km=1.0, **road)
    assert short["fare_inr"] == 26 and short["is_estimate"] is True  # min fare = base for 1.5 km
    day = fare(distance_km=5.0, **road)
    assert day["breakdown"] == {"base": 26, "distance": round(3.5 * 17.14), "night_surcharge": 0}
    night = fare(distance_km=5.0, time=f"{TUE}T01:30:00+05:30", **road)
    assert night["breakdown"]["night_surcharge"] == round((26 + 60) * 0.25)
    assert night["fare_inr"] == sum(night["breakdown"].values())


@pytest.mark.usefixtures("demo_fares")
def test_fare_cab_surge_bounds() -> None:
    road = {"mode": "cab", "from_stop_id": None, "to_stop_id": None}
    off = fare(distance_km=10, time=f"{TUE}T13:00:00+05:30", wait_min=0, **road)
    assert off["breakdown"]["surge"] == 0 and off["is_estimate"] is True
    worst = fare(distance_km=10, time=f"{TUE}T09:00:00+05:30", wait_min=60, **road)
    meter = worst["breakdown"]["base"] + worst["breakdown"]["distance"]
    assert worst["breakdown"]["surge"] == round(meter * 0.3)  # capped at 1.3


@pytest.mark.usefixtures("demo_fares")
def test_fare_missing_rule_is_estimate() -> None:
    nashik_metro = fare(
        city="nashik", mode="metro", distance_km=6, from_stop_id="NSK:S_1", to_stop_id="NSK:S_2"
    )
    assert nashik_metro["is_estimate"] is True  # no Nashik metro: Pune slabs, flagged
    assert nashik_metro["fare_inr"] == 20


@pytest.mark.usefixtures("demo_fares")
def test_fare_rules_can_come_from_db() -> None:
    try:
        fare_stub.set_fare_rules(
            [{"city": "pune", "mode": "bus", "kind": "slab", "max_km": 999, "base_fare": 12}]
        )
        assert fare()["fare_inr"] == 12
    finally:
        fare_stub.reset_fare_rules()
    real = fare()  # back to processed/fare_rules.csv (D4 table, not the demo table)
    assert real["fare_inr"] != 12 and real["is_estimate"] is False


# ---------------------------------------------------------------- rank
def test_rank_weighted_order_and_ties() -> None:
    item = load_fixture("models/rank.input.json")["items"][0]
    weights = {"time": 0.1, "cost": 0.6, "safety": 0.1, "crowd": 0.1, "walk": 0.0, "on_time": 0.1}
    out = rank_stub.predict([{**item, "weights": weights}])[0]
    assert [r["journey_id"] for r in out["ranked"]] == ["j_001", "j_002"]  # cheaper wins on cost weight
    walk = {**weights, "cost": 0.0, "walk": 0.6}
    out = rank_stub.predict([{**item, "weights": walk}])[0]
    assert [r["journey_id"] for r in out["ranked"]] == ["j_002", "j_001"]
    scores = [r["personal_score"] for r in out["ranked"]]
    assert scores == sorted(scores, reverse=True)

    same = {"journey_id": "j_a", "time_min": 30, "cost_inr": 20, "crowd_score": 0.5, "safety_score": 0.5,
            "walk_m": 100, "p_on_time": 0.8}  # fmt: skip
    tied = [same, {**same, "journey_id": "j_b"}, {**same, "journey_id": "j_c"}]
    out = rank_stub.predict([{**item, "candidates": tied}])[0]
    assert [r["journey_id"] for r in out["ranked"]] == ["j_a", "j_b", "j_c"]
