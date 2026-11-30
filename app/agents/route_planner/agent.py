"""Route planner agent (Agent 3). Doc 2 §5, Backend Guide §9 Agent 3 and §12. Deterministic, never an LLM.

run(input) -> RoutePlannerOutput {"candidates": [Journey], "engine": "otp", "engine_version", status ...}

Both ends must lie in the same city box (utils/cities), else status="error": outside_service_area or
cross_city. The city picks the OTP router (routing client) and these per-city rules:
  Mumbai    local trains and metro are searched separately ("train" and "metro" instead of "rail", each
            with its own nearest stations), so a metro station next door cannot hide the local-train
            options; no journey with an auto leg in the island city, where autos may not run.

Round 1 (parallel, one OTP query each):
  walk      WALK                        unless the straight line alone is beyond OTP's 2 h direct-walk cap
                                        (it would return nothing)
  bus       BUS + WALK                  if bus allowed
  rail      SUBWAY and/or RAIL + WALK   if metro / train allowed
  transit   all allowed transit + WALK  mixed, only when more than one transit mode is allowed
  car       CAR                         if auto or cab allowed -> a direct auto and a direct cab journey
  nearest   metro/rail station to origin and to destination (when auto + metro/train allowed)
Round 2 (parallel, within the remaining budget):
  auto + metro  When the nearest station is beyond walking distance (> ACCESS_WALK_M), a CAR leg to/from
                that station and a SUBWAY/RAIL + WALK plan from/to it are joined into one journey. OTP drops
                such options itself (worse than direct car), but they are cheaper than a cab.
  departures    For the best transit options with fewer than 3 known departures: the next trips of the
                same route at the boarding stop (Agent 6).
Then: dedupe (same ordered legs; duplicates become alternatives), sort by arrival, ids j_001.., cap.

Budget: OTP_TIMEOUT_MS (400 ms) for the whole agent, or the city's planner_budget_ms when larger (Mumbai).
This is the target: once it is spent, the side searches still running are dropped with a warning and round 2
is skipped. The searches that carry the answer (essential(): all transit modes together, and the car path) may
run on up to the hard limit (OTP_HARD_TIMEOUT_MS, never past the request deadline), because giving up on them
leaves no route at all. OTP unreachable (or no query answered in time), or no journey at all, returns
status="error": code routing_unavailable with a retry message, or no_routes (the only fatal case, §12).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Final

from app.agents.route_planner import otp_client as conv
from app.agents.route_planner.dedupe import dedupe, first_transit, merge_alternatives, rank_key
from app.clients.routing_client import (
    OTP_MODE_SETS,
    Departure,
    OTPQueryError,
    OTPUnavailable,
    RoutingClient,
    get_routing_client,
)
from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.agents import RoutePlannerInput, RoutePlannerOutput
from app.schemas.journey import Journey, LegDeparture
from app.utils import cities
from app.utils.geo import city_containing, haversine_m

log = get_logger(__name__)

ENGINE: Final = "otp"
ACCESS_WALK_M: Final = 1200.0  # beyond this network distance to a station, add an auto access/egress option
MAX_STATION_M: Final = 15000
AUTO_PICKUP_MIN: Final = 3  # minutes between booking an auto and boarding (scheduling buffer only)
TRANSFER_BUFFER_MIN: Final = 2
AUTO_SPEED_KMH: Final = 35.0  # optimistic, only to start the metro search; infeasible runs are dropped
MIN_ROUND2_MS: Final = 60
# OTP's maxDirectStreetDuration (2 h) at its walking speed, 1.33 m/s (routing/*/router-config.json)
MAX_DIRECT_WALK_M: Final = 2 * 3600 * 1.33
NEXT_DEPARTURES: Final = 3
BEST_TRANSIT_FOR_DEPARTURES: Final = 3
RETRY_MESSAGE: Final = "Route planning is temporarily unavailable. Please try again in a minute."
NO_ROUTE_MESSAGE: Final = "No route was found for this trip and time. Try a different time or nearby place."
OUTSIDE_MESSAGE: Final = "We cover Pune, Mumbai and Nashik."
CROSS_CITY_MESSAGE: Final = (
    "Trips are planned within one city. Choose a start and destination in the same city."
)

OTP_TRANSIT: Final = {"bus": ("BUS",), "metro": ("SUBWAY",), "train": ("RAIL",)}


def rail_groups(modes_allowed: list[str], separate: bool = False) -> dict[str, tuple[str, ...]]:
    """The station-based searches: one "rail" group, or "metro" and "train" apart (separate_rail_search)."""
    kinds = [k for k in ("metro", "train") if k in modes_allowed]
    if not kinds:
        return {}
    if separate and len(kinds) > 1:
        return {k: OTP_TRANSIT[k] for k in kinds}
    return {"rail": tuple(m for k in kinds for m in OTP_TRANSIT[k])}


def mode_sets(modes_allowed: list[str], separate_rail: bool = False) -> dict[str, tuple[str, ...]]:
    allowed = set(modes_allowed)
    sets: dict[str, tuple[str, ...]] = {"walk": OTP_MODE_SETS["walk"]}
    if "bus" in allowed:
        sets["bus"] = OTP_MODE_SETS["bus"]
    for label, modes in rail_groups(modes_allowed, separate_rail).items():
        sets[label] = (*modes, "WALK")
    transit = tuple(m for k in ("bus", "metro", "train") if k in allowed for m in OTP_TRANSIT[k])
    if len(transit) > 1:
        sets["transit"] = (*transit, "WALK")
    if allowed & {"auto", "cab"}:
        sets["car"] = OTP_MODE_SETS["car"]
    return sets


def essential(sets: dict[str, tuple[str, ...]]) -> set[str]:
    """The mode sets an answer cannot do without: the widest transit search (else walking) and the car."""
    transit = [name for name in ("transit", "bus", "rail", "metro", "train") if name in sets]
    main = transit[0] if transit else "walk"
    return {name for name in (main, "car") if name in sets}


def _search_window_s(inp: RoutePlannerInput) -> int | None:
    if inp.arrive_by is None:
        return None
    span = (inp.arrive_by - inp.depart_after).total_seconds()
    return int(min(max(span, 30 * 60), 3 * 3600))


@dataclass(frozen=True)
class _Stations:
    """The nearest station of one rail group to each end (round 1), for the auto + rail combinations."""

    modes: tuple[str, ...]
    origin: list[dict[str, Any]]
    destination: list[dict[str, Any]]


class _Run:
    """State of one planner call."""

    def __init__(
        self,
        inp: RoutePlannerInput,
        client: RoutingClient,
        budget_ms: int,
        city: str = cities.DEFAULT_CITY,
        hard_ms: int | None = None,
    ) -> None:
        self.inp = inp
        self.separate_rail = cities.config(city).separate_rail_search
        self.client = client
        self.t0 = time.monotonic()
        self.budget_s = budget_ms / 1000
        self.hard_s = max(budget_ms, hard_ms or budget_ms) / 1000
        self.origin = (inp.origin.lat, inp.origin.lon)
        self.dest = (inp.destination.lat, inp.destination.lon)
        self.warnings: list[str] = []
        self.unreachable = False
        self.answered = 0
        self.succeeded = 0  # queries that returned data (not a timeout or GraphQL error)
        self.feeds: dict[str, str] = {}  # prefixed route id -> OTP feed id (for follow-up departure queries)

    def remember_feeds(self, itinerary: dict[str, Any], city: str) -> None:
        for leg in itinerary.get("legs", []):
            route = leg.get("route") or {}
            if route.get("gtfsId"):
                self.feeds[conv.to_prefixed(route["gtfsId"], city)] = route["gtfsId"].split(":", 1)[0]

    def remaining_s(self) -> float:
        return max(0.0, self.budget_s - (time.monotonic() - self.t0))

    def hard_remaining_s(self) -> float:
        return max(0.0, self.hard_s - (time.monotonic() - self.t0))

    def timed_out(self, label: str) -> None:
        """A query given up on: OTP is up, it just did not answer in time."""
        self.answered += 1
        self.warnings.append(f"routing_partial:{label}")
        log.warning("otp_query_failed", extra={"query": label, "error": "timeout"})

    async def guarded(self, label: str, coro: Awaitable[Any]) -> Any:
        try:
            result = await coro
            self.answered += 1
            self.succeeded += 1
            return result
        except OTPUnavailable as exc:
            self.unreachable = True
            log.warning("otp_unreachable", extra={"query": label, "error": exc.message})
        except OTPQueryError as exc:
            self.answered += 1  # OTP answered (late or with an error): it is up
            self.warnings.append(f"routing_partial:{label}")
            log.warning("otp_query_failed", extra={"query": label, "error": str(exc)})
        return None

    # ------------------------------------------------------------ round 1
    async def round1(self) -> tuple[dict[str, dict[str, Any] | None], list[_Stations]]:
        sets = mode_sets(list(self.inp.modes_allowed), self.separate_rail)
        if haversine_m(*self.origin, *self.dest) > MAX_DIRECT_WALK_M:
            sets.pop("walk", None)
        timeout = self.hard_remaining_s()
        window = _search_window_s(self.inp)
        tasks: dict[str, Awaitable[Any]] = {
            name: self.guarded(
                name,
                self.client.plan(
                    self.origin,
                    self.dest,
                    self.inp.depart_after,
                    modes=modes,
                    search_window_s=window if name not in ("walk", "car") else None,
                    timeout_s=timeout,
                ),
            )
            for name, modes in sets.items()
        }
        groups = rail_groups(list(self.inp.modes_allowed), self.separate_rail) if "car" in sets else {}
        for label, modes in groups.items():
            for end, point in (("o", self.origin), ("d", self.dest)):
                tasks[f"near_{end}_{label}"] = self.guarded(
                    "nearest",
                    self.client.nearest_stations(
                        *point, modes=modes, max_distance_m=MAX_STATION_M, timeout_s=timeout
                    ),
                )
        results = await self.gather_round1(tasks, essential(sets))
        plans = {k: results.get(k) for k in sets}
        stations = [
            _Stations(modes, results.get(f"near_o_{label}") or [], results.get(f"near_d_{label}") or [])
            for label, modes in groups.items()
        ]
        return plans, [s for s in stations if s.origin or s.destination]

    async def gather_round1(self, queries: dict[str, Awaitable[Any]], keep: set[str]) -> dict[str, Any]:
        """Run the queries together. Wait the soft budget for all of them, then only for the essential ones
        (up to the hard limit); whatever is still running is cancelled and reported as partial."""
        tasks = {name: asyncio.ensure_future(query) for name, query in queries.items()}
        try:
            if tasks:
                _, pending = await asyncio.wait(tasks.values(), timeout=self.remaining_s())
                needed = {tasks[name] for name in keep if name in tasks} & pending
                if needed:
                    await asyncio.wait(needed, timeout=self.hard_remaining_s())
        finally:
            late = [name for name, task in tasks.items() if not task.done()]
            for name in late:
                tasks[name].cancel()
            await asyncio.gather(*(tasks[name] for name in late), return_exceptions=True)
        for name in late:
            self.timed_out("nearest" if name.startswith("near_") else name)
        return {name: None if name in late else task.result() for name, task in tasks.items()}

    # ------------------------------------------------------------ round 2: auto + metro / train
    async def auto_rail(self, stations: _Stations) -> list[Journey]:
        rail_modes = (*stations.modes, "WALK")
        near_o, near_d = stations.origin, stations.destination
        s_o = near_o[0] if near_o and (near_o[0].get("distance") or 0) > ACCESS_WALK_M else None
        s_d = near_d[0] if near_d and (near_d[0].get("distance") or 0) > ACCESS_WALK_M else None
        if s_o is None and s_d is None:
            return []
        if s_o and s_d and s_o["gtfsId"] == s_d["gtfsId"]:
            return []
        start = (s_o["lat"], s_o["lon"]) if s_o else self.origin
        end = (s_d["lat"], s_d["lon"]) if s_d else self.dest
        est_access = (
            timedelta(minutes=(haversine_m(*self.origin, *start) / 1000 * 1.2) / AUTO_SPEED_KMH * 60)
            if s_o
            else timedelta(0)
        )
        timeout = self.remaining_s()
        jobs: dict[str, Awaitable[Any]] = {
            "rail": self.guarded(
                "auto_rail",
                self.client.plan(
                    start, end, self.inp.depart_after + est_access, modes=rail_modes, timeout_s=timeout
                ),
            ),
        }
        if s_o:
            jobs["car_o"] = self.guarded(
                "auto_rail",
                self.client.plan(
                    self.origin,
                    start,
                    self.inp.depart_after,
                    modes=("CAR",),
                    num_itineraries=1,
                    timeout_s=timeout,
                ),
            )
        if s_d:
            jobs["car_d"] = self.guarded(
                "auto_rail",
                self.client.plan(
                    end,
                    self.dest,
                    self.inp.depart_after,
                    modes=("CAR",),
                    num_itineraries=1,
                    timeout_s=timeout,
                ),
            )
        res = dict(zip(jobs, await asyncio.gather(*jobs.values()), strict=True))
        rail_plan = res.get("rail") or {}
        car_o = ((res.get("car_o") or {}).get("itineraries") or [None])[0]
        car_d = ((res.get("car_d") or {}).get("itineraries") or [None])[0]
        if (s_o and not car_o) or (s_d and not car_d):
            return []
        out: list[Journey] = []
        for itin in rail_plan.get("itineraries") or []:
            if not any(lg.get("transitLeg") for lg in itin["legs"]):
                continue
            legs, overrides = self._combine(itin, car_o, car_d)
            if legs is None:
                continue
            city = conv.itinerary_city(itin, self.origin)
            self.remember_feeds(itin, city)
            try:
                out.append(conv.build_journey(legs, city, mode_overrides=overrides))
            except (conv.UnsupportedItinerary, ValueError) as exc:
                log.warning("auto_rail_skipped", extra={"error": str(exc)})
        return out

    def _combine(
        self,
        itin: dict[str, Any],
        car_o: dict[str, Any] | None,
        car_d: dict[str, Any] | None,
    ) -> tuple[list[dict[str, Any]] | None, dict[int, str]]:
        legs: list[dict[str, Any]] = list(itin["legs"])
        overrides: dict[int, str] = {}
        depart_ms = self.inp.depart_after.timestamp() * 1000
        if car_o:
            car = dict(car_o["legs"][0])
            dur = car_o["endTime"] - car_o["startTime"]
            car.update(
                startTime=depart_ms,
                endTime=depart_ms + dur,
                distance=sum(float(lg.get("distance") or 0) for lg in car_o["legs"]),
            )
            car["to"] = {**car_o["legs"][-1]["to"], "stop": legs[0]["from"].get("stop")}
            ready = depart_ms + dur + TRANSFER_BUFFER_MIN * 60000
            if legs[0]["startTime"] < ready:  # metro leaves before the auto arrives: not feasible
                return None, {}
            legs = [car, *legs]
            overrides[0] = "auto"
        if car_d:
            car = dict(car_d["legs"][0])
            dur = car_d["endTime"] - car_d["startTime"]
            begin = legs[-1]["endTime"] + AUTO_PICKUP_MIN * 60000
            car.update(
                startTime=begin,
                endTime=begin + dur,
                distance=sum(float(lg.get("distance") or 0) for lg in car_d["legs"]),
            )
            car["from"] = {**car_d["legs"][0]["from"], "stop": legs[-1]["to"].get("stop")}
            legs = [*legs, car]
            overrides[len(legs) - 1] = "auto"
        return legs, overrides

    # ------------------------------------------------------------ round 2: next departures
    async def fill_departures(self, journeys: list[Journey]) -> list[Journey]:
        ranked = sorted((j for j in journeys if first_transit(j)), key=rank_key)
        targets = [j for j in ranked[:BEST_TRANSIT_FOR_DEPARTURES] if _known_departures(j) < NEXT_DEPARTURES]
        if not targets:
            return journeys
        timeout = self.remaining_s()

        async def one(j: Journey) -> tuple[str, list[Departure]] | None:
            found = first_transit(j)
            assert found is not None
            leg = found[1]
            feed = self.feeds.get(leg.route_id or "")
            if not feed or not leg.from_.stop_id:
                return None
            got = await self.guarded(
                "departures",
                self.client.departures(
                    conv.to_otp_id(leg.from_.stop_id, feed),
                    conv.to_otp_id(leg.route_id or "", feed),
                    leg.depart - timedelta(seconds=1),
                    n=NEXT_DEPARTURES + 1,
                    towards_stop=conv.to_otp_id(leg.to.stop_id, feed) if leg.to.stop_id else None,
                    timeout_s=timeout,
                ),
            )
            return (j.journey_id, got) if got else None

        results = await asyncio.gather(*(one(j) for j in targets))
        found_deps = {r[0]: r[1] for r in results if r}
        out = []
        for j in journeys:
            deps = found_deps.get(j.journey_id)
            if deps:
                found = first_transit(j)
                assert found is not None
                leg = found[1]
                feed = self.feeds.get(leg.route_id or "", "")
                alight = conv.to_otp_id(leg.to.stop_id, feed) if leg.to.stop_id else None
                extra = [
                    LegDeparture(
                        trip_id=conv.to_prefixed(d.trip_id, j.city),
                        depart=d.depart,
                        arrive=d.arrivals.get(alight) if alight else None,
                    )
                    for d in deps
                ]
                j = merge_alternatives(j, extra)
            out.append(j)
        return out


def autos_permitted(journey: Journey) -> bool:
    """False when an auto leg starts or ends where autos may not run (utils/cities.no_auto_zones)."""
    return all(
        cities.auto_allowed(
            journey.city,
            *((e.lat, e.lon) for e in (leg.from_, leg.to) if e.lat is not None and e.lon is not None),
        )
        for leg in journey.legs
        if leg.mode == "auto"
    )


def _known_departures(journey: Journey) -> int:
    found = first_transit(journey)
    return len(found[1].alternatives or []) if found else 0


def error_output(code: str, message: str, version: str, warnings: list[str]) -> RoutePlannerOutput:
    return RoutePlannerOutput(
        candidates=[],
        engine=ENGINE,
        engine_version=version,
        status="error",
        error_code=code,
        message=message,
        warnings=warnings,
    )


async def run(
    input: RoutePlannerInput,
    *,
    client: RoutingClient | None = None,
    budget_ms: int | None = None,
    hard_ms: int | None = None,
) -> RoutePlannerOutput:
    """Run the route planner agent."""
    start = city_containing(input.origin.lat, input.origin.lon)
    end = city_containing(input.destination.lat, input.destination.lon)
    if start is None or end is None:
        return error_output("outside_service_area", OUTSIDE_MESSAGE, "otp-unknown", [])
    if start != end:
        return error_output("cross_city", CROSS_CITY_MESSAGE, "otp-unknown", [])
    otp = client or get_routing_client()
    budget = (
        budget_ms
        if budget_ms is not None
        else max(get_settings().OTP_TIMEOUT_MS, cities.config(start).planner_budget_ms)
    )
    hard = hard_ms if hard_ms is not None else get_settings().OTP_HARD_TIMEOUT_MS
    state = _Run(input, otp, budget, start, hard)
    plans, stations = await state.round1()
    if state.unreachable and state.answered == 0:
        return error_output("routing_unavailable", RETRY_MESSAGE, "otp-unknown", state.warnings)

    allowed = set(input.modes_allowed)
    journeys: list[Journey] = []
    for name, plan in plans.items():
        for itin in (plan or {}).get("itineraries") or []:
            try:
                if name == "car":
                    for road in ("auto", "cab"):
                        if road in allowed:
                            journeys.append(
                                conv.direct_road_journey(itin, road, state.origin, input.depart_after)
                            )
                    break  # one direct car path is enough
                city = conv.itinerary_city(itin, state.origin)
                state.remember_feeds(itin, city)
                journeys.append(conv.itinerary_to_journey(itin, state.origin))
            except (conv.UnsupportedItinerary, ValueError) as exc:
                log.info("itinerary_skipped", extra={"mode_set": name, "error": str(exc)})

    combos: list[Journey] = []
    if stations and state.remaining_s() * 1000 >= MIN_ROUND2_MS:
        for found in await asyncio.gather(*(state.auto_rail(s) for s in stations)):
            combos.extend(found)
    elif stations:
        state.warnings.append("routing_partial:auto_rail")
    unique = dedupe([j for j in journeys + combos if autos_permitted(j)])
    unique.sort(key=rank_key)
    unique = [j.model_copy(update={"journey_id": f"j_{i + 1:03d}"}) for i, j in enumerate(unique)]
    if state.remaining_s() * 1000 >= MIN_ROUND2_MS:
        unique = await state.fill_departures(unique)
    elif any(first_transit(j) for j in unique):
        state.warnings.append("routing_partial:departures")

    # asked (once, then cached) only of a router that just answered: after timeouts it would cost seconds more
    version = await otp.server_version(start) if state.succeeded else "otp-unknown"
    if not unique:
        # unreachable, or every query timed out / failed (e.g. OTP still warming up): retry, not "no route"
        if state.unreachable or state.succeeded == 0:
            return error_output("routing_unavailable", RETRY_MESSAGE, version, state.warnings)
        return error_output("no_routes", NO_ROUTE_MESSAGE, version, state.warnings)
    return RoutePlannerOutput(
        candidates=unique[: input.max_results],
        engine=ENGINE,
        engine_version=version,
        warnings=sorted(set(state.warnings)),
    )
