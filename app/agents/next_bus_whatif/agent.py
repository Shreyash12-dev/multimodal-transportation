"""Next-bus and What-If agent (Agent 6). Doc 2 §5 Agent 6, Backend Guide §9 Agent 6.

run(NextBusWhatIfInput) -> NextBusWhatIfOutput {"next_bus_advice", "what_if", "latest_safe_departure",
                                                "warnings"}

(a) Next bus, for the top journey when its first transit leg is a bus:
    1. Trips: the leg's own trip plus its next departures at the boarding stop. The route planner filled them
       from OTP departures (Leg.alternatives); when fewer than 3 are known and a routing client is given, OTP
       departures are queried here. The first NEXT_BUSES (4) are compared.
    2. One crowd batch and one delay batch for those trips (same §10.2 inputs as the Scoring agent: headways,
       bus type, weather, live delay, holidays; slack to the deadline for each trip).
    3. Live positions: live:{trip_id} from Redis (written by GTFS-Realtime pollers) shifts the departure.
       When no trip has live data the times are the schedule: reason_code "estimate_from_schedule" and the
       warning live_bus_missing (softer wording in the app and the explanation).
    4. next_bus_rule.decide(): wait or take_now, with the deadline and budget re-checked for the later bus.
       p_on_time of a trip = the delay model's p_on_time for that bus with the slack left after it (the
       journey's other legs keep their scheduled times).
(b) What-If and latest safe departure: whatif.py, one Scoring-agent call for all moved copies.
(a) and (b) run concurrently. Nothing here fails the request: a missing piece is left out (null / empty).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

from app.agents.next_bus_whatif import whatif
from app.agents.next_bus_whatif.next_bus_rule import BusOption, decide
from app.agents.route_planner import otp_client as conv
from app.agents.route_planner.dedupe import first_transit
from app.agents.scoring import agent as scoring
from app.clients.model_client import ModelClient, get_model_client
from app.clients.routing_client import RoutingClient
from app.clients.traffic_client import road_etas
from app.clients.weather_client import weather_for
from app.core.config import get_settings
from app.core.logging import get_logger
from app.data.cache import Cache, get_cache
from app.data.reference import ReferenceData, get_reference_data
from app.schemas.agents import NextBusWhatIfInput, NextBusWhatIfOutput, ScoringInput, ScoringOutput
from app.schemas.journey import Journey, Leg, LegDeparture
from app.schemas.response import Bus, NextBusAdvice, WhatIfItem
from app.schemas.scoring import ScoredJourney
from app.utils.cities import CITIES
from app.utils.time import add_minutes, minutes_between, to_ist

log = get_logger(__name__)

NEXT_BUSES: Final = 4
MIN_KNOWN: Final = 3
SCHEDULE_REASON: Final = "estimate_from_schedule"
LIVE_MISSING: Final = "live_bus_missing"
# feed id per city and mode for an OTP departures query (routing/<city>/build-config.json feed ids)
FEED_FOR: Final[dict[tuple[str, str], str]] = {(k, "bus"): c.bus_feed for k, c in CITIES.items()}

ScoreFn = Callable[[ScoringInput], Awaitable[ScoringOutput]]


@dataclass
class NextBusDeps:
    models: ModelClient | None = None
    reference: ReferenceData | None = None
    cache: Cache | None = None
    use_cache: bool = True
    weather: Any = None
    traffic: Any = None
    routing: RoutingClient | None = None  # None: no extra OTP query, the planner's departures are used
    request_id: str | None = None
    night_mode: bool | None = None

    def scoring_deps(self) -> scoring.ScoringDeps:
        return scoring.ScoringDeps(
            models=self.models,
            reference=self.reference,
            cache=self.cache,
            weather=self.weather,
            traffic=self.traffic,
            request_id=self.request_id,
            use_cache=self.use_cache,
        )


# ---------------------------------------------------------------- trips at the boarding stop
def known_trips(leg: Leg) -> list[LegDeparture]:
    assert leg.trip_id is not None
    by_trip = {d.trip_id: d for d in leg.alternatives or []}
    by_trip.setdefault(leg.trip_id, LegDeparture(trip_id=leg.trip_id, depart=leg.depart, arrive=leg.arrive))
    trips = [d for d in by_trip.values() if d.depart >= leg.depart]
    return sorted(trips, key=lambda d: d.depart)


async def otp_trips(routing: RoutingClient, journey: Journey, leg: Leg) -> list[LegDeparture]:
    feed = FEED_FOR.get((journey.city, leg.mode))
    if feed is None or not leg.from_.stop_id or not leg.route_id:
        return []
    try:
        found = await routing.departures(
            conv.to_otp_id(leg.from_.stop_id, feed),
            conv.to_otp_id(leg.route_id, feed),
            leg.depart - timedelta(seconds=1),
            n=NEXT_BUSES,
            towards_stop=conv.to_otp_id(leg.to.stop_id, feed) if leg.to.stop_id else None,
        )
    except Exception as exc:  # routing is optional here: the known trips are still compared
        log.warning("next_bus_departures_failed", extra={"error": type(exc).__name__})
        return []
    alight = conv.to_otp_id(leg.to.stop_id, feed) if leg.to.stop_id else None
    return [
        LegDeparture(
            trip_id=conv.to_prefixed(d.trip_id, journey.city),
            depart=d.depart,
            arrive=d.arrivals.get(alight) if alight else None,
        )
        for d in found
    ]


def trip_leg(leg: Leg, d: LegDeparture) -> Leg:
    ride = leg.arrive - leg.depart
    arrive = d.arrive if d.arrive is not None and d.arrive > d.depart else d.depart + ride
    return leg.model_copy(
        update={
            "trip_id": d.trip_id,
            "depart": d.depart,
            "arrive": arrive,
            "alternatives": None,
        }
    )


# ---------------------------------------------------------------- (a) next bus
async def next_bus(
    inp: NextBusWhatIfInput, top: ScoredJourney, journey: Journey, deps: NextBusDeps
) -> tuple[NextBusAdvice | None, list[str]]:
    found = first_transit(journey)
    if found is None or found[1].mode != "bus" or found[1].trip_id is None:
        return None, []
    _, leg = found
    trips = known_trips(leg)
    if len(trips) < MIN_KNOWN and deps.routing is not None:
        merged = {d.trip_id: d for d in [*trips, *await otp_trips(deps.routing, journey, leg)]}
        trips = sorted((d for d in merged.values() if d.depart >= leg.depart), key=lambda d: d.depart)
    trips = trips[:NEXT_BUSES]
    legs = [trip_leg(leg, d) for d in trips]
    singles = [
        Journey(
            journey_id=journey.journey_id,
            city=journey.city,
            legs=[lg],
            transfers=0,
            scheduled_total_min=minutes_between(lg.depart, lg.arrive),
        )
        for lg in legs
    ]
    models = deps.models or get_model_client()
    reference = deps.reference or get_reference_data()
    cache = (deps.cache if deps.cache is not None else get_cache()) if deps.use_cache else None
    ctx, _ = await scoring.gather_context(
        singles, reference, cache, deps.weather or weather_for, deps.traffic or road_etas
    )
    settings = get_settings()
    # minutes from the end of this bus leg to the door (later legs + last-mile pickup wait)
    downstream = minutes_between(leg.arrive, scoring.scheduled_arrival(journey))
    crowd_items: list[dict[str, Any] | None] = []
    delay_items: list[dict[str, Any] | None] = []
    for single, lg in zip(singles, legs, strict=True):
        slack = (
            minutes_between(add_minutes(lg.arrive, downstream), inp.constraints.arrive_by)
            if inp.constraints.arrive_by is not None
            else float(settings.DEFAULT_SLACK_MIN)
        )
        c_item, _ = scoring.crowd_item(ctx, single, lg)
        d_item = scoring.delay_item(ctx, single, lg, slack)
        crowd_items.append(c_item.model_dump(mode="json") if c_item is not None else None)
        delay_items.append(d_item.model_dump(mode="json") if d_item is not None else None)
    crowd_out, delay_out, warnings = await _predict(models, crowd_items, delay_items, deps.request_id)

    live = {lg.trip_id: ctx.live[lg.trip_id] for lg in legs if lg.trip_id in ctx.live}
    options: list[BusOption] = []
    buses: list[Bus] = []
    for lg, c, d in zip(legs, crowd_out, delay_out, strict=True):
        level, _, seat = (
            (str(c["crowd_level"]), float(c["load_pct"]) / 100, float(c["seat_chance"]))
            if c
            else scoring.DEFAULT_CROWD
        )
        d50, _, p_on = (
            (float(d["delay_p50_min"]), float(d["delay_p90_min"]), float(d["p_on_time"]))
            if d
            else scoring.DEFAULT_DELAY
        )
        depart = add_minutes(lg.depart, live.get(lg.trip_id or "", 0.0))
        options.append(
            BusOption(
                trip_id=lg.trip_id or "",
                depart=depart,
                crowd_level=level,
                seat_chance=seat,
                p_on_time=p_on,
                arrival_p50=add_minutes(lg.arrive, max(0.0, d50) + downstream),
                cost_inr=top.metrics.total_cost_inr,  # same route and fare stage for every trip
            )
        )
        buses.append(
            Bus(
                trip_id=lg.trip_id or "",
                arrives_in_min=round(max(0.0, minutes_between(inp.now, depart)), 1),
                crowd_level=level,
                seat_chance=round(seat, 2),
                route_short_name=leg.route_short_name,
                stop_name=leg.from_.stop_name or leg.from_.name,
                lat=leg.from_.lat,
                lon=leg.from_.lon,
            )
        )
    result = decide(
        options,
        max_extra_wait_min=inp.max_extra_wait_min,
        min_p_on_time=inp.constraints.min_p_on_time if inp.constraints.arrive_by is not None else None,
        crowd_weight=inp.weights.crowd,
        crowd_weight_threshold=settings.CROWD_WEIGHT_THRESHOLD,
        arrive_by=inp.constraints.arrive_by,
        max_cost_inr=inp.constraints.max_cost_inr,
    )
    if not live:
        warnings.append(LIVE_MISSING)
    log.info(
        "next_bus_rule",
        extra={"decision": result.decision, "rule_code": result.rule_code, "live": bool(live)},
    )
    advice = NextBusAdvice(
        decision=result.decision,
        extra_wait_min=result.extra_wait_min,
        reason_code=result.rule_code if live else SCHEDULE_REASON,
        buses=buses,
        p_on_time_if_wait=round(result.p_on_time_if_wait, 3)
        if result.p_on_time_if_wait is not None
        else None,
    )
    return advice, warnings


async def _predict(
    models: ModelClient,
    crowd_items: list[dict[str, Any] | None],
    delay_items: list[dict[str, Any] | None],
    request_id: str | None,
) -> tuple[list[dict[str, Any] | None], list[dict[str, Any] | None], list[str]]:
    """ONE crowd batch and ONE delay batch (concurrently); a missing item or a failed batch -> None."""

    async def batch(
        model: str, items: list[dict[str, Any] | None]
    ) -> tuple[list[dict[str, Any] | None], list[str]]:
        sent = [i for i in items if i is not None]
        if not sent:
            return [None] * len(items), []
        try:
            res = await models.predict(model, sent, request_id)  # type: ignore[arg-type]
        except Exception as exc:
            log.warning("next_bus_model_failed", extra={"model": model, "error": type(exc).__name__})
            return [None] * len(items), [scoring.DEFAULT_WARNING[model]]
        answers = iter(res.items)
        return [next(answers) if i is not None else None for i in items], list(res.warnings)

    (c, cw), (d, dw) = await asyncio.gather(batch("crowd", crowd_items), batch("delay", delay_items))
    return c, d, [*cw, *dw]


# ---------------------------------------------------------------- (b) what-if
async def what_if(
    inp: NextBusWhatIfInput, top: ScoredJourney, journey: Journey, score: ScoreFn
) -> tuple[list[WhatIfItem], datetime | None, list[str]]:
    now = inp.now
    offsets = whatif.offsets_for(journey.city, now, inp.offsets, inp.language)
    c = inp.constraints
    safe: list[float] = []
    if c.arrive_by is not None and c.min_p_on_time is not None:
        safe = whatif.safe_candidates(now, c.arrive_by, top.metrics.time_min_p50)
    deltas = [o.delta_min for o in offsets] + safe
    moved = [
        whatif.move_journey(journey, delta, now, f"{journey.journey_id}_w{i}")
        for i, delta in enumerate(deltas)
    ]
    out = await score(ScoringInput(journeys=moved, constraints=c, now=now))
    metrics = [s.metrics for s in out.scored]
    items = [
        WhatIfItem(
            label=o.label,
            depart=o.depart(now),
            time_min=round(m.time_min_p50 + whatif.extra_wait_min(journey, j, o.delta_min, now), 1),
            cost_inr=round(m.total_cost_inr, 2),
            crowd_level=m.crowd_level,
            p_on_time=round(m.p_on_time, 3),
        )
        for o, j, m in zip(offsets, moved, metrics, strict=False)
    ]
    latest = None
    if safe and c.min_p_on_time is not None:
        delta = whatif.latest_safe(safe, [m.p_on_time for m in metrics[len(offsets) :]], c.min_p_on_time)
        if delta is not None:
            latest = to_ist(add_minutes(now, delta)).replace(second=0, microsecond=0)
    return items, latest, list(out.warnings)


# ---------------------------------------------------------------- agent
async def run(
    input: NextBusWhatIfInput,
    deps: NextBusDeps | None = None,
    *,
    include_whatif: bool = True,
    score: ScoreFn | None = None,
) -> NextBusWhatIfOutput:
    """Run the next-bus and what-if agent on the first of top_journeys."""
    d = deps or NextBusDeps()
    if not input.top_journeys:
        return NextBusWhatIfOutput()
    top = input.top_journeys[0]
    journey = next((j for j in input.journeys if j.journey_id == top.journey_id), None)
    if journey is None:
        return NextBusWhatIfOutput()

    async def default_score(si: ScoringInput) -> ScoringOutput:
        return await scoring.run(si.model_copy(update={"night_mode": d.night_mode}), d.scoring_deps())

    async def nb() -> tuple[NextBusAdvice | None, list[str]]:
        try:
            return await next_bus(input, top, journey, d)
        except Exception as exc:  # optional output: leave it out, never fail the request
            log.warning("next_bus_failed", extra={"error": type(exc).__name__, "request_id": d.request_id})
            return None, []

    async def wi() -> tuple[list[WhatIfItem], datetime | None, list[str]]:
        if not include_whatif:
            return [], None, []
        try:
            return await what_if(input, top, journey, score or default_score)
        except Exception as exc:
            log.warning("what_if_failed", extra={"error": type(exc).__name__, "request_id": d.request_id})
            return [], None, []

    (advice, w1), (items, latest, w2) = await asyncio.gather(nb(), wi())
    return NextBusWhatIfOutput(
        next_bus_advice=advice,
        what_if=items,
        latest_safe_departure=latest,
        warnings=list(dict.fromkeys([*w1, *w2])),
    )
