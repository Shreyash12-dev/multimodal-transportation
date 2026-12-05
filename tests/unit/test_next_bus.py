"""Next-bus and What-If agent (Agent 6): the take-now / wait rule (every branch), peak windows, what-if
offsets, latest safe departure, and the agent on hand-built journeys with stub models."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest

from app.agents.next_bus_whatif import agent, next_bus_rule, peak_hours, whatif
from app.agents.next_bus_whatif.next_bus_rule import BusOption, decide
from app.clients.routing_client import Departure
from app.schemas.agents import NextBusWhatIfInput, ScoringInput, ScoringOutput
from app.schemas.common import Weights
from app.schemas.journey import Journey, LegDeparture
from app.schemas.request import Constraints
from app.schemas.scoring import ScoredJourney
from app.utils.time import IST
from tests.journey_builders import T0, at, bus_journey, cab_journey, no_weather, reference, spy

NOW = datetime(2026, 11, 12, 7, 40, tzinfo=IST)  # Thursday
W = Weights(time=0.2, cost=0.25, safety=0.1, crowd=0.15, walk=0.2, on_time=0.1)


def bus(
    trip: str, minutes: float, crowd: str, p: float = 0.9, arrive_min: float = 60, cost: float = 35
) -> BusOption:
    return BusOption(
        trip_id=trip,
        depart=NOW + timedelta(minutes=minutes),
        crowd_level=crowd,
        seat_chance=0.1,
        p_on_time=p,
        arrival_p50=NOW + timedelta(minutes=arrive_min),
        cost_inr=cost,
    )


def rule(buses: list[BusOption], **kw: Any) -> next_bus_rule.RuleResult:
    args: dict[str, Any] = {
        "max_extra_wait_min": 10,
        "min_p_on_time": 0.7,
        "crowd_weight": 0.2,
        "crowd_weight_threshold": 0.15,
        "arrive_by": NOW + timedelta(minutes=80),
        "max_cost_inr": 100,
    }
    args.update(kw)
    return decide(buses, **args)


# ---------------------------------------------------------------- rule: every branch
def test_wait_when_everything_holds() -> None:
    r = rule([bus("PUN:A", 3, "High"), bus("PUN:B", 9, "Medium", p=0.85)])
    assert (r.decision, r.extra_wait_min, r.rule_code, r.p_on_time_if_wait) == (
        "wait",
        6.0,
        "next_bus_less_crowded",
        0.85,
    )


def test_two_levels_lower_also_waits() -> None:
    assert rule([bus("PUN:A", 3, "High"), bus("PUN:B", 9, "Low")]).decision == "wait"


@pytest.mark.parametrize(
    ("buses", "kw", "code"),
    [
        ([bus("PUN:A", 3, "High")], {}, "no_next_bus"),
        ([bus("PUN:A", 3, "Medium"), bus("PUN:B", 9, "Low")], {}, "first_bus_not_crowded"),
        ([bus("PUN:A", 3, "High"), bus("PUN:B", 9, "High")], {}, "next_bus_not_less_crowded"),
        ([bus("PUN:A", 3, "High"), bus("PUN:B", 14, "Low")], {}, "wait_too_long"),
        ([bus("PUN:A", 3, "High"), bus("PUN:B", 9, "Low", p=0.6)], {}, "low_on_time_prob_if_wait"),
        ([bus("PUN:A", 3, "High"), bus("PUN:B", 9, "Low", arrive_min=85)], {}, "too_late_if_wait"),
        ([bus("PUN:A", 3, "High"), bus("PUN:B", 9, "Low", cost=120)], {}, "over_budget_if_wait"),
        ([bus("PUN:A", 3, "High"), bus("PUN:B", 9, "Low")], {"crowd_weight": 0.1}, "crowd_not_priority"),
    ],
)
def test_take_now_branches(buses: list[BusOption], kw: dict[str, Any], code: str) -> None:
    r = rule(buses, **kw)
    assert (r.decision, r.extra_wait_min, r.rule_code) == ("take_now", 0.0, code)


def test_boundaries_are_inclusive() -> None:
    r = rule(
        [bus("PUN:A", 0, "High"), bus("PUN:B", 10, "Medium", p=0.7, arrive_min=80, cost=100)],
        crowd_weight=0.15,
    )
    assert r.decision == "wait" and r.extra_wait_min == 10


def test_no_deadline_or_budget_skips_those_checks() -> None:
    r = rule(
        [bus("PUN:A", 3, "High"), bus("PUN:B", 9, "Low", p=0.1, arrive_min=500, cost=999)],
        min_p_on_time=None,
        arrive_by=None,
        max_cost_inr=None,
    )
    assert r.decision == "wait"


# ---------------------------------------------------------------- peak windows
def test_peak_windows_per_city() -> None:
    assert peak_hours.peak_departure("pune", NOW) == NOW.replace(hour=8, minute=0)
    assert peak_hours.after_peak_departure("pune", NOW) == NOW.replace(hour=11, minute=0)
    assert peak_hours.peak_departure("mumbai", NOW) == NOW.replace(hour=7, minute=40)  # already in peak
    assert peak_hours.after_peak_departure("mumbai", NOW) == NOW.replace(hour=10, minute=30)
    assert peak_hours.peak_departure("nashik", NOW) == NOW.replace(hour=8, minute=30)
    noon = NOW.replace(hour=12)
    assert peak_hours.peak_departure("pune", noon) == noon.replace(hour=17, minute=30)
    late = NOW.replace(hour=22)
    assert peak_hours.peak_departure("pune", late) == (late + timedelta(days=1)).replace(hour=8, minute=0)
    assert peak_hours.is_peak("pune", NOW.replace(hour=9)) and not peak_hours.is_peak("pune", noon)


def test_whatif_offsets_and_labels() -> None:
    offs = whatif.offsets_for("pune", NOW, [0, 20, "peak", "after_peak"], "en")
    assert [(o.label, o.delta_min) for o in offs] == [
        ("Leave now", 0.0),
        ("Leave +20 min", 20.0),
        ("Peak", 20.0),
        ("After peak", 200.0),
    ]
    assert [o.label for o in whatif.offsets_for("pune", NOW, [0, 20], "mr")] == [
        "आता निघा",
        "+20 मिनिटांनी निघा",
    ]


# ---------------------------------------------------------------- latest safe departure
def test_safe_candidates_step_back_to_now() -> None:
    assert whatif.safe_candidates(NOW, NOW + timedelta(minutes=80), 33) == [
        45,
        40,
        35,
        30,
        25,
        20,
        15,
        10,
        5,
        0,
    ]
    assert whatif.safe_candidates(NOW, NOW + timedelta(minutes=30), 40) == [0.0]  # no room at all
    long = whatif.safe_candidates(NOW, NOW + timedelta(hours=5), 30)
    assert len(long) <= whatif.MAX_STEPS + 2 and long[0] <= 270 and long[-1] == 0


def test_latest_safe_picks_first_meeting_threshold() -> None:
    assert whatif.latest_safe([20, 15, 10, 5, 0], [0.4, 0.65, 0.72, 0.9, 0.95], 0.7) == 10
    assert whatif.latest_safe([20, 0], [0.1, 0.2], 0.7) is None


def test_shift_journey() -> None:
    j = bus_journey()
    moved = whatif.shift_journey(j, 20, "j_001_w1")
    assert moved.journey_id == "j_001_w1"
    assert [leg.depart - old.depart for leg, old in zip(moved.legs, j.legs, strict=True)] == [
        timedelta(minutes=20)
    ] * 3


# ---------------------------------------------------------------- agent
def scored(j: Journey, **m: Any) -> ScoredJourney:
    metrics: dict[str, Any] = {
        "time_min_p50": 55,
        "time_min_p90": 65,
        "p_on_time": 0.9,
        "total_cost_inr": 35,
        "cost_is_estimate": False,
        "crowd_level": "Medium",
        "crowd_score": 0.5,
        "seat_chance": 0.4,
        "safety_score": 0.7,
        "walk_m": 450,
    }
    metrics.update(m)
    metrics["time_min_p90"] = max(metrics["time_min_p90"], metrics["time_min_p50"])
    return ScoredJourney.model_validate(
        {"journey_id": j.journey_id, "metrics": metrics, "model_versions": {}}
    )


def test_moving_a_journey_takes_the_next_trip_that_can_be_caught() -> None:
    # walk 0-4.4 min, bus 10-48, walk after; later trips 15 and 30 minutes after the first
    j = with_departures(bus_journey(), [15, 30])

    def moved(delta: float) -> Journey:
        return whatif.move_journey(j, delta, T0, "j_001_w1")

    same_bus = moved(5)  # at the stop at 9.4 min: the 10 minute bus is still caught
    assert [leg.depart for leg in same_bus.legs] == [at(5), at(10), at(48)]
    assert same_bus.legs[1].trip_id == "PUN:125_0810_01"
    missed = moved(10)  # at the stop at 14.4: the next bus, at 25, and arrival 15 minutes later
    assert missed.legs[1].trip_id == "PUN:125_15" and missed.legs[1].depart == at(25)
    assert missed.legs[2].depart == at(63) and missed.legs[0].depart == at(15)  # walk just in time
    assert whatif.extra_wait_min(j, missed, 10, T0) == pytest.approx(5)
    assert whatif.extra_wait_min(j, same_bus, 5, T0) == 0
    beyond = moved(60)  # no known trip that late: the same pattern an hour later
    assert [leg.depart - old.depart for leg, old in zip(beyond.legs, j.legs, strict=True)] == [
        timedelta(minutes=60)
    ] * 3
    assert moved(0).legs[1].depart == j.legs[1].depart


async def test_latest_safe_departure_does_not_outlast_the_bus_it_needs() -> None:
    j = with_departures(bus_journey(), [15, 30])
    deadline = at(60)  # the first trip arrives about 50; the next one, about 65, is too late

    async def by_arrival(si: ScoringInput) -> ScoringOutput:
        return ScoringOutput(
            scored=[scored(m, p_on_time=0.95 if m.legs[-1].arrive <= deadline else 0.1) for m in si.journeys]
        )

    inp = nb_input(
        j,
        top_journeys=[scored(j, time_min_p50=50)],
        constraints=Constraints(arrive_by=deadline, min_p_on_time=0.7),
    )
    deps = agent.NextBusDeps(models=spy(), reference=reference(), use_cache=False, weather=no_weather)
    out = await agent.run(inp, deps, score=by_arrival)
    # arrive_by - time_p50 is 10 min, but leaving then misses the 10 minute bus (4.4 min of walking)
    assert out.latest_safe_departure == at(5)


def with_departures(j: Journey, minutes: list[int]) -> Journey:
    leg = j.legs[1]
    alts = [
        LegDeparture(
            trip_id=f"PUN:125_{m:02d}",
            depart=leg.depart + timedelta(minutes=m),
            arrive=leg.arrive + timedelta(minutes=m),
        )
        for m in minutes
    ]
    legs = [j.legs[0], leg.model_copy(update={"alternatives": alts}), j.legs[2]]
    return j.model_copy(update={"legs": legs})


def nb_input(j: Journey, **kw: Any) -> NextBusWhatIfInput:
    args: dict[str, Any] = {
        "top_journeys": [scored(j)],
        "now": T0,
        "constraints": Constraints(max_cost_inr=100, arrive_by=T0 + timedelta(minutes=90), min_p_on_time=0.7),
        "weights": W,
        "journeys": [j],
    }
    args.update(kw)
    return NextBusWhatIfInput(**args)


async def test_next_bus_scores_trips_in_one_batch_each() -> None:
    j = with_departures(bus_journey(), [15, 30, 45, 60])
    models = spy()
    deps = agent.NextBusDeps(models=models, reference=reference(), use_cache=False, weather=no_weather)
    out = await agent.run(nb_input(j), deps, include_whatif=False)
    advice = out.next_bus_advice
    assert advice is not None
    assert [b.trip_id for b in advice.buses] == ["PUN:125_0810_01", "PUN:125_15", "PUN:125_30", "PUN:125_45"]
    assert [b.arrives_in_min for b in advice.buses] == [10, 25, 40, 55]
    assert models.calls == [("crowd", 4), ("delay", 4)]  # one batch each, never per bus
    assert advice.reason_code == "estimate_from_schedule" and "live_bus_missing" in out.warnings
    assert advice.buses[0].stop_name is None and advice.buses[0].lat == j.legs[1].from_.lat
    # each trip gets its own slack to the deadline (later bus, less slack)
    slacks = [i["slack_min"] for i in models.seen["delay"]]
    assert slacks == sorted(slacks, reverse=True) and slacks[0] - slacks[1] == pytest.approx(15)
    assert out.what_if == [] and out.latest_safe_departure is None


class LiveCache:
    """Cache double: live:{trip} for the first trip only."""

    def __init__(self, live: dict[str, float]) -> None:
        self.live = live

    async def get_many(self, keys: list[str]) -> list[Any]:
        return [{"delay_min": self.live[k[5:]]} if k[5:] in self.live else None for k in keys]

    async def set_many(self, values: dict[str, Any], ttl_s: int) -> bool:
        return True


async def test_live_positions_shift_the_bus_and_keep_the_rule_code() -> None:
    j = with_departures(bus_journey(), [15])
    deps = agent.NextBusDeps(
        models=spy(),
        reference=reference(),
        cache=LiveCache({"PUN:125_0810_01": 4.0}),  # type: ignore[arg-type]
        weather=no_weather,
    )
    out = await agent.run(nb_input(j), deps, include_whatif=False)
    assert out.next_bus_advice is not None
    assert out.next_bus_advice.buses[0].arrives_in_min == 14
    assert out.next_bus_advice.reason_code != "estimate_from_schedule"
    assert "live_bus_missing" not in out.warnings


class FakeRouting:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    async def departures(self, stop_id: str, route_id: str, after: datetime, **kw: Any) -> list[Departure]:
        self.calls.append((stop_id, route_id))
        return [
            Departure("PMPML:125_X1", "PMPML:125", 0, after + timedelta(minutes=16), {"PMPML:S_2": after}),
            Departure("PMPML:125_X2", "PMPML:125", 0, after + timedelta(minutes=31), {}),
        ]


async def test_otp_departures_fill_missing_trips() -> None:
    j = bus_journey()  # no alternatives
    routing = FakeRouting()
    deps = agent.NextBusDeps(
        models=spy(),
        reference=reference(),
        use_cache=False,
        weather=no_weather,
        routing=routing,  # type: ignore[arg-type]
    )
    out = await agent.run(nb_input(j), deps, include_whatif=False)
    assert routing.calls == [("PMPML:S_1", "PMPML:125")]
    assert out.next_bus_advice is not None
    assert [b.trip_id for b in out.next_bus_advice.buses] == ["PUN:125_0810_01", "PUN:125_X1", "PUN:125_X2"]


async def test_no_bus_leg_means_no_advice() -> None:
    j = cab_journey()
    out = await agent.run(
        nb_input(j, top_journeys=[scored(j, walk_m=0)]),
        agent.NextBusDeps(models=spy(), reference=reference(), use_cache=False, weather=no_weather),
        include_whatif=False,
    )
    assert out.next_bus_advice is None and out.warnings == []


async def test_what_if_one_scoring_call_and_latest_safe_departure() -> None:
    j = bus_journey()
    calls: list[int] = []

    async def fake_score(si: ScoringInput) -> ScoringOutput:
        calls.append(len(si.journeys))
        out = []
        for moved in si.journeys:
            delta = (moved.legs[0].depart - j.legs[0].depart).total_seconds() / 60
            p = 0.95 if delta <= 15 else 0.5  # leaving more than 15 min later is risky
            out.append(scored(moved, p_on_time=p, time_min_p50=55 + delta / 10, crowd_level="High"))
        return ScoringOutput(scored=out, warnings=["crowd_is_estimate"])

    inp = nb_input(j, offsets=[0, 20, "peak", "after_peak"])
    deps = agent.NextBusDeps(models=spy(), reference=reference(), use_cache=False, weather=no_weather)
    out = await agent.run(inp, deps, score=fake_score)
    assert len(calls) == 1  # what-if + safe-departure candidates in ONE scoring call
    assert [w.label for w in out.what_if] == ["Leave now", "Leave +20 min", "Peak", "After peak"]
    assert out.what_if[0].depart == T0 and out.what_if[1].depart == T0 + timedelta(minutes=20)
    assert out.what_if[3].depart == T0.replace(hour=11)
    assert out.latest_safe_departure == T0 + timedelta(minutes=15)
    assert "crowd_is_estimate" in out.warnings


async def test_what_if_real_scoring_chain() -> None:
    j = with_departures(bus_journey(), [15, 30])
    deps = agent.NextBusDeps(models=spy(), reference=reference(), use_cache=False, weather=no_weather)
    out = await agent.run(nb_input(j), deps)
    assert len(out.what_if) == 4 and out.next_bus_advice is not None
    assert all(w.cost_inr > 0 and w.time_min > 0 for w in out.what_if)
    assert out.latest_safe_departure is not None and out.latest_safe_departure >= T0


async def test_failures_leave_the_parts_out() -> None:
    j = bus_journey()

    async def broken_score(si: ScoringInput) -> ScoringOutput:
        raise RuntimeError("scoring down")

    out = await agent.run(
        nb_input(j),
        agent.NextBusDeps(models=spy(), reference=reference(), use_cache=False, weather=no_weather),
        score=broken_score,
    )
    assert out.what_if == [] and out.latest_safe_departure is None and out.next_bus_advice is not None
    assert await agent.run(nb_input(j, top_journeys=[])) == agent.NextBusWhatIfOutput()
