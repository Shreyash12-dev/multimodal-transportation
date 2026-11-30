"""OpenTripPlanner 2 client over the GTFS GraphQL API (POST {OTP_URL}/otp/gtfs/v1).

Transport only: queries and raw JSON in, raw OTP objects out. Conversion to Journey objects lives in
app/agents/route_planner/otp_client.py.

- plan(): one itinerary search for a mode set (WALK; BUS+WALK; SUBWAY/RAIL+WALK; mixed; CAR), depart-after
  or arrive-by, numItineraries, optional searchWindow. Legs carry stops, intermediate stops, trip stop times
  (for stop_sequence / stops_total), route and trip ids and the encoded legGeometry polyline.
- departures(): next N trips of one route at one stop (stoptimesForPatterns), ascending, same direction.
- nearest_stations(): nearest SUBWAY/RAIL stops (for auto + metro combinations).
- feeds(): the feed ids a router has loaded (per-city health check).
- server_version() and warm_up(): the API calls warm_up() at startup so the first user query is not cold
  (OTP's first query takes ~1.5 s, warm ones ~100-200 ms on the Pune graph).

Routers: one OTP server per graph. Every query picks its router by the city box of its origin
(departures by the stop's feed). By default every city uses OTP_URL (one graph with all three cities,
routing/all); set OTP_URL_PUNE / OTP_URL_MUMBAI / OTP_URL_NASHIK to serve a city from its own graph.

Answers that do not depend on the time of day are kept in memory for STATIC_TTL_S: the nearest stations of a
point and the CAR path between two points (OTP has no traffic data; callers replace its timestamps with their
own). On a long trip they are among the slowest queries.

One keep-alive httpx.AsyncClient per process; every call has a hard timeout (OTP_TIMEOUT_MS, the
route-planner budget of Backend Guide §12). Connection failures raise OTPUnavailable (fatal for /v1/plan);
timeouts and GraphQL errors raise OTPQueryError (the planner drops that mode set and continues).
"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

import httpx

from app.core.config import get_settings
from app.core.errors import RoutingUnavailable
from app.core.logging import get_logger
from app.utils.cities import CITIES, DEFAULT_CITY, FEED_CITY
from app.utils.geo import city_for_point
from app.utils.time import IST

log = get_logger(__name__)

GRAPHQL_PATH: Final = "/otp/gtfs/v1"
STATIC_TTL_S: Final = 3600.0  # time-independent answers: short enough to pick up a rebuilt graph
STATIC_MAX: Final = 512

# OTP transport modes per planner mode set (Backend Guide §9 Agent 3 step 2)
OTP_MODE_SETS: Final[dict[str, tuple[str, ...]]] = {
    "walk": ("WALK",),
    "bus": ("BUS", "WALK"),
    "rail": ("SUBWAY", "RAIL", "WALK"),
    "transit": ("BUS", "SUBWAY", "RAIL", "WALK"),
    "car": ("CAR",),
}

PLACE_FIELDS = "name lat lon stop { gtfsId name code }"
PLAN_QUERY: Final = """
query Plan($from: InputCoordinates!, $to: InputCoordinates!, $date: String!, $time: String!,
           $arriveBy: Boolean, $modes: [TransportMode], $n: Int, $searchWindow: Long) {
  plan(from: $from, to: $to, date: $date, time: $time, arriveBy: $arriveBy, transportModes: $modes,
       numItineraries: $n, searchWindow: $searchWindow) {
    routingErrors { code description }
    itineraries {
      startTime endTime duration walkDistance
      legs {
        mode startTime endTime distance duration transitLeg serviceDate
        from { __PLACE__ }
        to { __PLACE__ }
        route { gtfsId shortName longName }
        trip { gtfsId directionId stoptimes { stop { gtfsId } stopPosition } }
        intermediatePlaces { name lat lon stop { gtfsId name } }
        legGeometry { points }
      }
    }
  }
}
""".replace("__PLACE__", PLACE_FIELDS)
DEPARTURES_QUERY: Final = """
query Departures($stop: String!, $start: Long!, $range: Int!, $n: Int!) {
  stop(id: $stop) {
    gtfsId name
    stoptimesForPatterns(startTime: $start, timeRange: $range, numberOfDepartures: $n, omitNonPickups: true) {
      pattern { code directionId route { gtfsId shortName } }
      stoptimes {
        scheduledDeparture serviceDay stopPosition
        trip { gtfsId stoptimes { stop { gtfsId } scheduledArrival } }
      }
    }
  }
}
"""
NEAREST_QUERY: Final = """
query Nearest($lat: Float!, $lon: Float!, $max: Int!, $n: Int!, $modes: [Mode]) {
  nearest(lat: $lat, lon: $lon, maxDistance: $max, maxResults: $n, filterByPlaceTypes: [STOP],
          filterByModes: $modes) {
    edges { node { distance place { ... on Stop { gtfsId name lat lon vehicleMode } } } }
  }
}
"""
FEEDS_QUERY: Final = """
query Feeds {
  feeds { feedId }
}
"""
SERVER_INFO_PATH: Final = "/otp/"  # REST server info: {"version": {"version": "2.6.0", ...}, ...}


class OTPUnavailable(RoutingUnavailable):
    """OTP cannot be reached (connection refused, DNS, HTTP 5xx)."""


class OTPQueryError(Exception):
    """A single query timed out or returned GraphQL errors; the caller drops it and continues."""


@dataclass(frozen=True)
class Departure:
    trip_id: str  # OTP id (FEED:local)
    route_id: str
    direction_id: int | None
    depart: datetime
    arrivals: dict[str, datetime]  # OTP stop id -> scheduled arrival of this trip


def _ms_to_ist(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, IST)


def _point_key(point: tuple[float, float]) -> tuple[float, float]:
    return round(point[0], 5), round(point[1], 5)  # about a metre


class RoutingClient:
    def __init__(
        self,
        base_url: str | None = None,
        *,
        timeout_ms: int | None = None,
        http: httpx.AsyncClient | None = None,
        city_urls: dict[str, str] | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.OTP_URL).rstrip("/")
        if city_urls is None:  # an explicit base_url means that one server for every city
            city_urls = {} if base_url else settings.otp_city_urls
        self.city_urls = {city: url.rstrip("/") for city, url in city_urls.items() if url}
        self.timeout_s = (timeout_ms if timeout_ms is not None else settings.OTP_TIMEOUT_MS) / 1000
        self._own_http = http is None
        self.http = http or httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(self.timeout_s, connect=min(self.timeout_s, 1.0)),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10, keepalive_expiry=60),
            headers={"Content-Type": "application/json"},
        )
        self._versions: dict[str, str] = {}  # router URL -> "otp-2.6.0"
        self._static: OrderedDict[tuple[Any, ...], tuple[float, Any]] = OrderedDict()

    def _kept(self, key: tuple[Any, ...]) -> Any | None:
        hit = self._static.get(key)
        if hit is None or hit[0] <= time.monotonic():
            return None
        self._static.move_to_end(key)
        return hit[1]

    def _keep(self, key: tuple[Any, ...], value: Any) -> None:
        self._static[key] = (time.monotonic() + STATIC_TTL_S, value)
        self._static.move_to_end(key)
        while len(self._static) > STATIC_MAX:
            self._static.popitem(last=False)

    def url_for(self, city: str) -> str:
        """The router that holds this city's graph."""
        return self.city_urls.get(city, self.base_url)

    def url_at(self, lat: float, lon: float) -> str:
        return self.url_for(city_for_point(lat, lon))

    async def aclose(self) -> None:
        if self._own_http:
            await self.http.aclose()

    # ---------------------------------------------------------------- transport
    async def query(
        self,
        operation: str,
        query: str,
        variables: dict[str, Any],
        timeout_s: float | None = None,
        *,
        url: str | None = None,
    ) -> dict[str, Any]:
        payload = {"operationName": operation, "query": query, "variables": variables}
        limit = timeout_s if timeout_s is not None else self.timeout_s
        try:
            resp = await asyncio.wait_for(
                self.http.post(
                    f"{url or self.base_url}{GRAPHQL_PATH}",
                    json=payload,
                    # per request, or the client's own default (OTP_TIMEOUT_MS) would cut a longer limit
                    timeout=httpx.Timeout(limit, connect=min(limit, 1.0)),
                ),
                timeout=limit,
            )
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise OTPQueryError(f"{operation}: timeout") from exc
        except httpx.TransportError as exc:  # connect refused, DNS, reset
            raise OTPUnavailable(f"OpenTripPlanner unreachable: {exc.__class__.__name__}") from exc
        if resp.status_code >= 500:
            raise OTPUnavailable(f"OpenTripPlanner HTTP {resp.status_code}")
        if resp.status_code != 200:
            raise OTPQueryError(f"{operation}: HTTP {resp.status_code}")
        try:
            body: dict[str, Any] = resp.json()
        except ValueError as exc:
            raise OTPQueryError(f"{operation}: response is not JSON") from exc
        if body.get("errors"):
            raise OTPQueryError(f"{operation}: {body['errors'][0].get('message', 'GraphQL error')}")
        data = body.get("data")
        if not isinstance(data, dict):
            raise OTPQueryError(f"{operation}: no data")
        return data

    # ---------------------------------------------------------------- queries
    async def plan(
        self,
        origin: tuple[float, float],
        destination: tuple[float, float],
        when: datetime,
        *,
        modes: Sequence[str],
        arrive_by: bool = False,
        num_itineraries: int | None = None,
        search_window_s: int | None = None,
        timeout_s: float | None = None,
    ) -> dict[str, Any]:
        """Raw OTP plan object: {"routingErrors": [...], "itineraries": [...]}; times are epoch ms."""
        local = when.astimezone(IST)
        variables: dict[str, Any] = {
            "from": {"lat": origin[0], "lon": origin[1]},
            "to": {"lat": destination[0], "lon": destination[1]},
            "date": local.strftime("%Y-%m-%d"),
            "time": local.strftime("%H:%M"),
            "arriveBy": arrive_by,
            "modes": [{"mode": m} for m in modes],
            "n": num_itineraries or get_settings().OTP_NUM_ITINERARIES,
            "searchWindow": search_window_s,
        }
        url = self.url_at(*origin)
        key: tuple[Any, ...] | None = None
        if list(modes) == ["CAR"] and not arrive_by:
            key = ("car", url, _point_key(origin), _point_key(destination), variables["n"])
            if (kept := self._kept(key)) is not None:
                cached: dict[str, Any] = kept
                return cached
        data = await self.query("Plan", PLAN_QUERY, variables, timeout_s, url=url)
        plan: dict[str, Any] = data.get("plan") or {"routingErrors": [], "itineraries": []}
        if key is not None and plan.get("itineraries"):
            self._keep(key, plan)
        return plan

    async def departures(
        self,
        stop_id: str,
        route_id: str,
        after: datetime,
        *,
        n: int = 4,
        direction_id: int | None = None,
        towards_stop: str | None = None,
        range_s: int = 3 * 3600,
        timeout_s: float | None = None,
    ) -> list[Departure]:
        """Next n departures of route_id at stop_id from `after`, ascending (OTP returns them newest first).

        towards_stop keeps only trips that reach that stop after leaving stop_id (the same direction as the
        user's
        leg; a route usually serves a stop in both directions)."""
        variables = {"stop": stop_id, "start": int(after.timestamp()), "range": range_s, "n": n}
        city = FEED_CITY.get(stop_id.partition(":")[0].upper(), DEFAULT_CITY)
        data = await self.query("Departures", DEPARTURES_QUERY, variables, timeout_s, url=self.url_for(city))
        stop = data.get("stop") or {}
        out: list[Departure] = []
        for pat in stop.get("stoptimesForPatterns") or []:
            pattern = pat.get("pattern") or {}
            if (pattern.get("route") or {}).get("gtfsId") != route_id:
                continue
            if direction_id is not None and pattern.get("directionId") not in (None, direction_id):
                continue
            for st in pat.get("stoptimes") or []:
                day = int(st["serviceDay"])
                trip = st.get("trip") or {}
                arrivals = {
                    s["stop"]["gtfsId"]: datetime.fromtimestamp(day + int(s["scheduledArrival"]), IST)
                    for s in trip.get("stoptimes") or []
                    if s.get("stop")
                }
                depart = datetime.fromtimestamp(day + int(st["scheduledDeparture"]), IST)
                if towards_stop is not None and not (
                    towards_stop in arrivals and arrivals[towards_stop] > depart
                ):
                    continue
                out.append(
                    Departure(
                        trip_id=trip.get("gtfsId", ""),
                        route_id=route_id,
                        direction_id=pattern.get("directionId"),
                        depart=depart,
                        arrivals=arrivals,
                    )
                )
        out.sort(key=lambda d: d.depart)
        return out[:n]

    async def nearest_stations(
        self,
        lat: float,
        lon: float,
        *,
        modes: Sequence[str] = ("SUBWAY", "RAIL"),
        max_distance_m: int = 15000,
        n: int = 1,
        timeout_s: float | None = None,
    ) -> list[dict[str, Any]]:
        """[{gtfsId, name, lat, lon, vehicleMode, distance}] nearest first."""
        variables = {"lat": lat, "lon": lon, "max": max_distance_m, "n": n, "modes": list(modes)}
        url = self.url_at(lat, lon)
        key = ("nearest", url, _point_key((lat, lon)), max_distance_m, n, tuple(modes))
        if (kept := self._kept(key)) is not None:
            found: list[dict[str, Any]] = kept
            return found
        data = await self.query("Nearest", NEAREST_QUERY, variables, timeout_s, url=url)
        edges = ((data.get("nearest") or {}).get("edges")) or []
        out = []
        for e in edges:
            node = e.get("node") or {}
            place = node.get("place") or {}
            if place.get("gtfsId"):
                out.append({**place, "distance": node.get("distance")})
        if out:
            self._keep(key, out)
        return out

    async def feeds(self, city: str = DEFAULT_CITY, timeout_s: float | None = None) -> list[str]:
        """Feed ids loaded in the router that serves `city`."""
        data = await self.query("Feeds", FEEDS_QUERY, {}, timeout_s, url=self.url_for(city))
        return [str(f["feedId"]) for f in data.get("feeds") or []]

    async def server_version(self, city: str = DEFAULT_CITY) -> str:
        """'otp-2.6.0' from GET /otp/ of the city's router (cached; 'otp-unknown' if it cannot be read)."""
        url = self.url_for(city)
        if url not in self._versions:
            try:
                resp = await asyncio.wait_for(
                    self.http.get(f"{url}{SERVER_INFO_PATH}"), timeout=max(self.timeout_s, 2.0)
                )
                version = (
                    ((resp.json() or {}).get("version") or {}).get("version")
                    if resp.status_code == 200
                    else None
                )
            except (TimeoutError, httpx.HTTPError, ValueError, AttributeError):
                version = None
            if not version:
                return "otp-unknown"
            self._versions[url] = f"otp-{version}"
        return self._versions[url]

    async def warm_up(self, city_names: Sequence[str] = tuple(CITIES)) -> bool:
        """One short plan per mode set + nearest + version query per city, so OTP's JIT compiler and caches
        are hot for the query shapes the planner sends. Never raises; True when every city answered."""
        when = datetime.now(IST).replace(hour=9, minute=0, second=0, microsecond=0) + timedelta(days=1)
        ok = True
        for city in city_names:
            lat, lon = CITIES[city].center
            try:
                await self.server_version(city)
                for modes in OTP_MODE_SETS.values():
                    await self.plan(
                        (lat, lon),
                        (lat + 0.02, lon + 0.02),
                        when,
                        modes=modes,
                        num_itineraries=2,
                        timeout_s=10.0,
                    )
                await self.nearest_stations(lat, lon, timeout_s=10.0)
                log.info("otp_warm", extra={"city": city, "otp_url": self.url_for(city)})
            except Exception as exc:  # warm-up must never break startup
                log.warning("otp_warm_failed", extra={"city": city, "error": str(exc)})
                ok = False
        return ok


_client: RoutingClient | None = None


def get_routing_client() -> RoutingClient:
    """Process-wide keep-alive client."""
    global _client
    if _client is None:
        _client = RoutingClient()
    return _client


async def close_routing_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
    _client = None
