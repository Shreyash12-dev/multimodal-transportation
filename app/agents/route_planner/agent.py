"""Route planner agent (Agent 3). Doc 2 §5, Backend Guide §9 Agent 3 and §12. Deterministic, never an LLM.

run(input) -> RoutePlannerOutput {"candidates": [Journey], "engine": "otp", "engine_version", status ...}

Round 1 (parallel, one OTP query each):
  walk      WALK                        always (OTP returns nothing beyond its 2 h direct-walk cap)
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

Budget: OTP_TIMEOUT_MS (400 ms) for the whole agent. A mode-set query that times out is dropped with a
warning. OTP unreachable (or no query answered in time), or no journey at all, returns status="error": code
routing_unavailable with a retry message, or no_routes (the only fatal case, §12).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable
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
from app.utils.geo import haversine_m

log = get_logger(__name__)

ENGINE: Final = "otp"
ACCESS_WALK_M: Final = 1200.0  # beyond this network distance to a station, add an auto access/egress option
MAX_STATION_M: Final = 15000
AUTO_PICKUP_MIN: Final = 3  # minutes between booking an auto and boarding (scheduling buffer only)
TRANSFER_BUFFER_MIN: Final = 2
AUTO_SPEED_KMH: Final = 35.0  # optimistic, only to start the metro search; infeasible runs are dropped
MIN_ROUND2_MS: Final = 60
NEXT_DEPARTURES: Final = 3
BEST_TRANSIT_FOR_DEPARTURES: Final = 3
RETRY_MESSAGE: Final = "Route planning is temporarily unavailable. Please try again in a minute."
NO_ROUTE_MESSAGE: Final = "No route was found for this trip and time. Try a different time or nearby place."

OTP_TRANSIT: Final = {"bus": ("BUS",), "metro": ("SUBWAY",), "train": ("RAIL",)}


def mode_sets(modes_allowed: list[str]) -> dict[str, tuple[str, ...]]:
    allowed = set(modes_allowed)
    sets: dict[str, tuple[str, ...]] = {"walk": OTP_MODE_SETS["walk"]}
    if "bus" in allowed:
        sets["bus"] = OTP_MODE_SETS["bus"]
    rail = tuple(m for k in ("metro", "train") if k in allowed for m in OTP_TRANSIT[k])
    if rail:
        sets["rail"] = (*rail, "WALK")
    transit = tuple(m for k in ("bus", "metro", "train") if k in allowed for m in OTP_TRANSIT[k])
    if len(transit) > 1:
        sets["transit"] = (*transit, "WALK")
    if allowed & {"auto", "cab"}:
        sets["car"] = OTP_MODE_SETS["car"]
    return sets


def _search_window_s(inp: RoutePlannerInput) -> int | None:
    if inp.arrive_by is None:
        return None
    span = (inp.arrive_by - inp.depart_after).total_seconds()
    return int(min(max(span, 30 * 60), 3 * 3600))


class _Run:
    """State of one planner call."""

    def __init__(self, inp: RoutePlannerInput, client: RoutingClient, budget_ms: int) -> None:
        self.inp = inp
        self.client = client
        self.t0 = time.monotonic()
        self.budget_s = budget_ms / 1000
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
    async def round1(
        self,
    ) -> tuple[dict[str, dict[str, Any] | None], list[dict[str, Any]], list[dict[str, Any]]]:
        sets = mode_sets(list(self.inp.modes_allowed))
        timeout = self.remaining_s()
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
        want_combo = "rail" in sets and "car" in sets
        rail_modes = tuple(m for m in sets.get("rail", ()) if m != "WALK")
        if want_combo:
            tasks["near_o"] = self.guarded(
                "nearest",
                self.client.nearest_stations(
                    *self.origin, modes=rail_modes, max_distance_m=MAX_STATION_M, timeout_s=timeout
                ),
            )
            tasks["near_d"] = self.guarded(
                "nearest",
                self.client.nearest_stations(
                    *self.dest, modes=rail_modes, max_distance_m=MAX_STATION_M, timeout_s=timeout
                ),
            )
        results = dict(zip(tasks, await asyncio.gather(*tasks.values()), strict=True))
        plans = {k: v for k, v in results.items() if k in sets}
        return plans, results.get("near_o") or [], results.get("near_d") or []

    # ------------------------------------------------------------ round 2: auto + metro
    async def auto_rail(self, near_o: list[dict[str, Any]], near_d: list[dict[str, Any]]) -> list[Journey]:
        rail_modes = mode_sets(list(self.inp.modes_allowed)).get("rail")
        if not rail_modes:
            return []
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
) -> RoutePlannerOutput:
    """Run the route planner agent."""
    otp = client or get_routing_client()
    state = _Run(input, otp, budget_ms if budget_ms is not None else get_settings().OTP_TIMEOUT_MS)
    plans, near_o, near_d = await state.round1()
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

    round2: list[Awaitable[Any]] = []
    if state.remaining_s() * 1000 >= MIN_ROUND2_MS and (near_o or near_d):
        round2.append(state.auto_rail(near_o, near_d))
    combos: list[Journey] = []
    if round2:
        combos = (await asyncio.gather(*round2))[0]
    elif near_o or near_d:
        state.warnings.append("routing_partial:auto_rail")
    unique = dedupe(journeys + combos)
    unique.sort(key=rank_key)
    unique = [j.model_copy(update={"journey_id": f"j_{i + 1:03d}"}) for i, j in enumerate(unique)]
    if state.remaining_s() * 1000 >= MIN_ROUND2_MS:
        unique = await state.fill_departures(unique)
    elif any(first_transit(j) for j in unique):
        state.warnings.append("routing_partial:departures")

    version = await otp.server_version() if state.answered else "otp-unknown"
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
