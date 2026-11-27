"""OTP itinerary -> Journey conversion for the route planner (Backend Guide §9 Agent 3 step 6). Pure.

IDs: OTP ids are "<feedId>:<gtfs id>". The feed id (routing/<city>/build-config.json) maps to a city and the
id becomes "<CITY PREFIX>:<gtfs id>", the same rule as scripts/load_gtfs.py: PMPML:S_2231 -> PUN:S_2231,
PMPML:125_0750_01 -> PUN:125_0750_01.
Modes: WALK -> walk, BUS/COACH/TROLLEYBUS -> bus, SUBWAY/TRAM/MONORAIL/FUNICULAR -> metro, RAIL -> train,
CAR -> auto (inside an auto + metro combination) or the direct auto / cab journeys built by the agent.
Display fields (O3): stop_name/lat/lon on stop endpoints, route_short_name on transit legs, one thinned
polyline per journey and one per walk / auto / cab leg (segment safety and accessibility in Agents 4-5);
stop_sequence / stops_total from the trip's stop times; intermediate stops on transit
legs.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from typing import Any, Final

from app.schemas.common import LatLon
from app.schemas.journey import Journey, Leg, LegEndpoint
from app.utils.geo import city_for_point, decode_polyline, haversine_m, thin_polyline
from app.utils.time import IST

CITY_PREFIX: Final = {"pune": "PUN", "mumbai": "MUM", "nashik": "NSK"}
# build-config.json feedId -> city
FEED_CITY: Final[dict[str, str]] = {
    "PMPML": "pune",
    "PUNEMETRO": "pune",
    "PUNERAIL": "pune",
    "BEST": "mumbai",
    "MUMBAIMETRO": "mumbai",
    "MUMBAIRAIL": "mumbai",
    "NASHIK": "nashik",
    "NASHIKRAIL": "nashik",
}
MODE_MAP: Final[dict[str, str]] = {
    "WALK": "walk",
    "BUS": "bus",
    "COACH": "bus",
    "TROLLEYBUS": "bus",
    "SUBWAY": "metro",
    "TRAM": "metro",
    "MONORAIL": "metro",
    "FUNICULAR": "metro",
    "RAIL": "train",
    "CAR": "auto",
}
POLYLINE_SPACING_M: Final = 30.0
MAX_POLYLINE_POINTS: Final = 400
MAX_LEG_POLYLINE_POINTS: Final = 100
STREET_MODES: Final = frozenset({"walk", "auto", "cab"})


class UnsupportedItinerary(ValueError):
    """Itinerary with a mode the app does not model (bicycle, ferry, flex ...)."""


def to_prefixed(otp_id: str, default_city: str | None = None) -> str:
    """'PMPML:S_2231' -> 'PUN:S_2231'. Unknown feeds use default_city (the journey's city)."""
    feed, _, local = otp_id.partition(":")
    if not local:
        feed, local = "", otp_id
    city = FEED_CITY.get(feed.upper()) or default_city
    if city is None:
        raise ValueError(f"unknown OTP feed {feed!r} in {otp_id!r}")
    return f"{CITY_PREFIX[city]}:{local}"


def to_otp_id(prefixed_id: str, feed: str) -> str:
    """Inverse for queries: 'PUN:S_2231' + feed 'PMPML' -> 'PMPML:S_2231'."""
    return f"{feed}:{prefixed_id.split(':', 1)[1]}"


def city_of_otp_id(otp_id: str) -> str | None:
    return FEED_CITY.get(otp_id.partition(":")[0].upper())


def ms_to_ist(ms: int | float) -> datetime:
    return datetime.fromtimestamp(ms / 1000, IST).replace(microsecond=0)


def itinerary_city(itinerary: dict[str, Any], fallback: tuple[float, float]) -> str:
    for leg in itinerary.get("legs", []):
        for obj in (leg.get("route"), leg.get("trip"), (leg.get("from") or {}).get("stop")):
            if obj and obj.get("gtfsId") and city_of_otp_id(obj["gtfsId"]):
                return city_of_otp_id(obj["gtfsId"]) or ""
    return city_for_point(*fallback)


def endpoint(place: dict[str, Any], city: str, label: str | None = None) -> LegEndpoint:
    stop = place.get("stop")
    lat, lon = round(float(place["lat"]), 6), round(float(place["lon"]), 6)
    if stop and stop.get("gtfsId"):
        return LegEndpoint(
            stop_id=to_prefixed(stop["gtfsId"], city),
            stop_name=stop.get("name") or place.get("name"),
            lat=lat,
            lon=lon,
        )
    return LegEndpoint(name=label or place.get("name") or None, lat=lat, lon=lon)


def _sequence(trip: dict[str, Any] | None, stop_otp_id: str | None) -> tuple[int | None, int | None]:
    if not trip or not trip.get("stoptimes"):
        return None, None
    times = trip["stoptimes"]
    seq = next(
        (
            int(st["stopPosition"])
            for st in times
            if (st.get("stop") or {}).get("gtfsId") == stop_otp_id and st.get("stopPosition") is not None
        ),
        None,
    )
    return seq, len(times)


def convert_leg(
    raw: dict[str, Any],
    leg_id: str,
    city: str,
    *,
    mode_override: str | None = None,
    first: bool = False,
    last: bool = False,
) -> Leg:
    otp_mode = raw.get("mode", "")
    mode = mode_override or MODE_MAP.get(otp_mode)
    if mode is None:
        raise UnsupportedItinerary(otp_mode)
    frm = endpoint(raw["from"], city, "Origin" if first else None)
    to = endpoint(raw["to"], city, "Destination" if last else None)
    data: dict[str, Any] = {
        "leg_id": leg_id,
        "mode": mode,
        "from": frm,
        "to": to,
        "depart": ms_to_ist(raw["startTime"]),
        "arrive": ms_to_ist(raw["endTime"]),
        "distance_m": round(float(raw.get("distance") or 0.0)),
    }
    if raw.get("transitLeg") and mode in ("bus", "metro", "train"):
        route, trip = raw.get("route") or {}, raw.get("trip") or {}
        data["route_id"] = to_prefixed(route["gtfsId"], city)
        data["trip_id"] = to_prefixed(trip["gtfsId"], city)
        data["route_short_name"] = route.get("shortName") or route.get("longName")
        seq, total = _sequence(trip, ((raw["from"] or {}).get("stop") or {}).get("gtfsId"))
        data["stop_sequence"], data["stops_total"] = seq, total
        inter = [endpoint(p, city) for p in raw.get("intermediatePlaces") or [] if p.get("stop")]
        data["intermediate_stops"] = inter or None
    if mode in STREET_MODES:
        data["polyline"] = thinned([leg_points(raw)], MAX_LEG_POLYLINE_POINTS)
    return Leg.model_validate(data)


def leg_points(raw: dict[str, Any]) -> list[tuple[float, float]]:
    pts = (raw.get("legGeometry") or {}).get("points")
    if pts:
        return decode_polyline(pts)
    return [(raw["from"]["lat"], raw["from"]["lon"]), (raw["to"]["lat"], raw["to"]["lon"])]


def thinned(segments: Iterable[list[tuple[float, float]]], max_points: int) -> list[LatLon]:
    """Join segments (dropping repeated joints), thin to POLYLINE_SPACING_M, widen until max_points fit."""
    pts: list[tuple[float, float]] = []
    for seg in segments:
        if pts and seg and haversine_m(*pts[-1], *seg[0]) < 1:
            seg = seg[1:]
        pts.extend(seg)
    spacing = POLYLINE_SPACING_M
    thin = thin_polyline(pts, spacing)
    while len(thin) > max_points:
        spacing *= 2
        thin = thin_polyline(pts, spacing)
    return [LatLon(lat=round(a, 5), lon=round(b, 5)) for a, b in thin]


def journey_polyline(raw_legs: Iterable[dict[str, Any]]) -> list[LatLon]:
    return thinned((leg_points(raw) for raw in raw_legs), MAX_POLYLINE_POINTS)


def _drop_empty_walks(raw_legs: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    keep = [
        r
        for r in raw_legs
        if not (
            r.get("mode") == "WALK" and float(r.get("distance") or 0) < 1 and r["endTime"] <= r["startTime"]
        )
    ]
    return keep or list(raw_legs[:1])


def build_journey(
    raw_legs: Sequence[dict[str, Any]],
    city: str,
    *,
    mode_overrides: dict[int, str] | None = None,
    journey_id: str = "j_tmp",
) -> Journey:
    """Journey from raw OTP legs (one itinerary, or the legs of an auto + metro combination)."""
    raw_legs = _drop_empty_walks(raw_legs)
    overrides = mode_overrides or {}
    legs = [
        convert_leg(
            r, f"l{i + 1}", city, mode_override=overrides.get(i), first=i == 0, last=i == len(raw_legs) - 1
        )
        for i, r in enumerate(raw_legs)
    ]
    transit = sum(1 for leg in legs if leg.mode in ("bus", "metro", "train"))
    total = (legs[-1].arrive - legs[0].depart).total_seconds() / 60
    return Journey(
        journey_id=journey_id,
        city=city,
        legs=legs,
        transfers=max(0, transit - 1),
        scheduled_total_min=round(total, 1),
        polyline=journey_polyline(raw_legs),
    )


def itinerary_to_journey(
    itinerary: dict[str, Any], origin: tuple[float, float], *, journey_id: str = "j_tmp"
) -> Journey:
    city = itinerary_city(itinerary, origin)
    return build_journey(itinerary["legs"], city, journey_id=journey_id)


def direct_road_journey(
    itinerary: dict[str, Any],
    mode: str,
    origin: tuple[float, float],
    depart: datetime,
    *,
    journey_id: str = "j_tmp",
) -> Journey:
    """Direct auto or cab journey from an OTP CAR itinerary, starting at the user's depart_after."""
    raw = dict(itinerary["legs"][0])
    if len(itinerary["legs"]) > 1:  # CAR may come with short walk legs; fold them into one road leg
        raw["to"] = itinerary["legs"][-1]["to"]
        raw["distance"] = sum(float(lg.get("distance") or 0) for lg in itinerary["legs"])
        raw["legGeometry"] = None
    duration_s = (itinerary["endTime"] - itinerary["startTime"]) / 1000
    start_ms = depart.timestamp() * 1000
    raw["startTime"], raw["endTime"] = start_ms, start_ms + duration_s * 1000
    city = city_for_point(*origin)
    journey = build_journey([raw], city, mode_overrides={0: mode}, journey_id=journey_id)
    if len(itinerary["legs"]) > 1:
        line = journey_polyline(itinerary["legs"])
        leg = journey.legs[0].model_copy(
            update={"polyline": thinned([[(p.lat, p.lon) for p in line]], MAX_LEG_POLYLINE_POINTS)}
        )
        journey = journey.model_copy(update={"polyline": line, "legs": [leg]})
    return journey


def shift_legs(raw_legs: Sequence[dict[str, Any]], delta: timedelta) -> list[dict[str, Any]]:
    ms = delta.total_seconds() * 1000
    return [{**r, "startTime": r["startTime"] + ms, "endTime": r["endTime"] + ms} for r in raw_legs]
