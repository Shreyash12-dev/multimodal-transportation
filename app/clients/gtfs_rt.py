"""(+) GTFS-Realtime feeds for the live bus poller (Doc 1 D8; Backend Guide §9 Agent 9 step 2).

GTFS_RT_FEEDS (JSON list in .env), one entry per operator that publishes a feed:
    [{"operator": "PMPML", "city": "pune", "vehicle_positions_url": "https://...",
      "trip_updates_url": "https://...", "headers": {"x-api-key": "..."}}]
Either URL may be missing. IDs get the city prefix (route "125" -> "PUN:125", trip "125_0750_01" ->
"PUN:125_0750_01") so they match the planner's journeys.
parse_vehicle_positions -> VehicleRow (timestamp, vehicle_id, route_id, trip_id, lat, lon): the D8 rows.
parse_trip_updates     -> TripDelay (trip_id, delay_min): written to Redis live:{trip_id} for the crowd
                          model's live_delay_min, the next-bus agent and the monitoring sweep.
A feed's delay is the first stop_time_update with an arrival or departure delay, else the trip's own delay.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import httpx
from google.transit import gtfs_realtime_pb2

from app.core.logging import get_logger
from app.schemas.common import PREFIX_BY_CITY
from app.utils.time import IST

log = get_logger(__name__)


@dataclass(frozen=True)
class FeedConfig:
    operator: str
    city: str
    vehicle_positions_url: str | None = None
    trip_updates_url: str | None = None
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def prefix(self) -> str:
        return PREFIX_BY_CITY[self.city]


@dataclass(frozen=True)
class VehicleRow:
    timestamp: datetime
    vehicle_id: str
    route_id: str | None
    trip_id: str | None
    lat: float
    lon: float


@dataclass(frozen=True)
class TripDelay:
    trip_id: str
    route_id: str | None
    delay_min: float


def parse_config(raw: str) -> list[FeedConfig]:
    """GTFS_RT_FEEDS -> feeds; a malformed value disables the poller (logged), never crashes the worker."""
    if not raw.strip():
        return []
    try:
        items = json.loads(raw)
        return [
            FeedConfig(
                operator=str(i["operator"]),
                city=str(i["city"]),
                vehicle_positions_url=i.get("vehicle_positions_url"),
                trip_updates_url=i.get("trip_updates_url"),
                headers={str(k): str(v) for k, v in (i.get("headers") or {}).items()},
            )
            for i in items
            if i.get("city") in PREFIX_BY_CITY
        ]
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        log.error("gtfs_rt_config_invalid", extra={"error": type(exc).__name__})
        return []


def _feed(data: bytes) -> Any:
    msg = gtfs_realtime_pb2.FeedMessage()
    msg.ParseFromString(data)
    return msg


def _pid(prefix: str, value: str) -> str | None:
    return f"{prefix}:{value}" if value else None


def parse_vehicle_positions(data: bytes, prefix: str) -> list[VehicleRow]:
    feed = _feed(data)
    default_ts = int(feed.header.timestamp) if feed.header.timestamp else 0
    out = []
    for ent in feed.entity:
        if not ent.HasField("vehicle"):
            continue
        v = ent.vehicle
        if not v.HasField("position"):
            continue
        ts = int(v.timestamp) or default_ts
        out.append(
            VehicleRow(
                timestamp=datetime.fromtimestamp(ts, IST),
                vehicle_id=v.vehicle.id or v.vehicle.label or ent.id,
                route_id=_pid(prefix, v.trip.route_id),
                trip_id=_pid(prefix, v.trip.trip_id),
                lat=round(float(v.position.latitude), 6),
                lon=round(float(v.position.longitude), 6),
            )
        )
    return out


def parse_trip_updates(data: bytes, prefix: str) -> list[TripDelay]:
    feed = _feed(data)
    out = []
    for ent in feed.entity:
        if not ent.HasField("trip_update"):
            continue
        tu = ent.trip_update
        trip = _pid(prefix, tu.trip.trip_id)
        if trip is None:
            continue
        delay_s: int | None = None
        for stu in tu.stop_time_update:
            for name in ("arrival", "departure"):
                if stu.HasField(name) and getattr(stu, name).HasField("delay"):
                    delay_s = int(getattr(stu, name).delay)
                    break
            if delay_s is not None:
                break
        if delay_s is None and tu.HasField("delay"):
            delay_s = int(tu.delay)
        if delay_s is not None:
            out.append(TripDelay(trip, _pid(prefix, tu.trip.route_id), round(delay_s / 60.0, 1)))
    return out


async def fetch(
    client: httpx.AsyncClient, url: str, headers: dict[str, str], timeout_s: float = 10.0
) -> bytes:
    r = await client.get(url, headers=headers, timeout=timeout_s)
    r.raise_for_status()
    return r.content
