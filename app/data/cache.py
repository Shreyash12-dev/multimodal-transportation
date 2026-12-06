"""Redis helpers with the exact keys and TTLs of Backend Guide §5.

    crowd:{route}:{stop}:{hour}:{daytype}   1 h     safety:{entity}:{hour}       6 h
    weather:{city}:{hour}                   1 h     partial:{request_id}        10 min
    journeys:{request_id}                   2 h     geocode:{normalised_query}  24 h
    rate:{user_id}:{minute}                 rate-limit counter for that minute
    (+) otp:{phone_hash}                    5 min   hashed OTP; otp_fail:/otp_send: are its attempt counters
    (+) traffic:{from}:{to}:{slot}          15 min  traffic ETA per corridor (3-decimal ends) and 15-min slot
    (+) live:{trip_id}                      {"delay_min": x}, written by GTFS-Realtime pollers (later)
    (+) routes:{sha256 of the planner input} 2 min  a complete route search, reused by re-plans of the trip

Graceful degradation: Redis is a cache, never a dependency. Any Redis error is logged and the call behaves
as a cache miss (get -> None, set -> False, rate counter -> 0). After an error Redis is skipped for a short
cool-down, so a dead Redis costs one fast failure, not one timeout per call.
"""

from __future__ import annotations

import hashlib
import re
import time
import unicodedata
from datetime import datetime
from typing import Any, Final, Literal

import orjson
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.logging import get_logger
from app.utils.time import IST

log = get_logger(__name__)

DayType = Literal["weekday", "saturday", "sunday", "holiday"]

TTL: Final[dict[str, int]] = {
    "crowd": 3600,
    "safety": 6 * 3600,
    "weather": 3600,
    "partial": 600,
    "journeys": 2 * 3600,
    "geocode": 24 * 3600,
    "routes": 120,
    "rate": 60,
}
OTP_SEND_WINDOW_S: Final = 15 * 60  # (+) otp_send:{phone_hash} counter window
TRAFFIC_TTL_S: Final = 15 * 60  # (+) traffic:{corridor}:{slot}
COOLDOWN_S: Final = 5.0
SOCKET_TIMEOUT_S: Final = 0.2


# ---------------------------------------------------------------- key builders
def day_type(when: datetime, is_holiday: bool = False) -> DayType:
    if is_holiday:
        return "holiday"
    wd = when.astimezone(IST).weekday()
    return "saturday" if wd == 5 else "sunday" if wd == 6 else "weekday"


def normalise_query(q: str) -> str:
    """Case-, width- and whitespace-insensitive form of a place query (works for Devanagari too)."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", q)).strip().casefold()


def crowd_key(route_id: str, stop_id: str, hour: int, daytype: DayType) -> str:
    return f"crowd:{route_id}:{stop_id}:{hour}:{daytype}"


def safety_key(entity: str, hour: int) -> str:
    return f"safety:{entity}:{hour}"


def weather_key(city: str, when: datetime) -> str:
    """Weather is date-specific: the hour part is the local date and hour, e.g. 2026-11-12T08."""
    return f"weather:{city}:{when.astimezone(IST).strftime('%Y-%m-%dT%H')}"


def routes_key(planner_input: Any) -> str:
    """Hashed, so the trip's coordinates do not appear in key names."""
    raw = orjson.dumps(planner_input, option=orjson.OPT_SORT_KEYS)
    return f"routes:{hashlib.sha256(raw).hexdigest()}"


def partial_key(request_id: str) -> str:
    return f"partial:{request_id}"


def journeys_key(request_id: str) -> str:
    return f"journeys:{request_id}"


def geocode_key(query: str) -> str:
    return f"geocode:{normalise_query(query)}"


def rate_key(user_id: str, minute: int) -> str:
    return f"rate:{user_id}:{minute}"


def otp_key(phone_hash: str) -> str:
    return f"otp:{phone_hash}"


def otp_fail_key(phone_hash: str) -> str:
    return f"otp_fail:{phone_hash}"


def otp_send_key(phone_hash: str) -> str:
    return f"otp_send:{phone_hash}"


def live_key(trip_id: str) -> str:
    return f"live:{trip_id}"


def traffic_key(from_lat: float, from_lon: float, to_lat: float, to_lon: float, slot: datetime) -> str:
    """Corridor = both ends rounded to 3 decimals (~100 m); slot = start of the 15-minute window (IST)."""
    return (
        f"traffic:{from_lat:.3f},{from_lon:.3f}:{to_lat:.3f},{to_lon:.3f}:"
        f"{slot.astimezone(IST).strftime('%Y-%m-%dT%H:%M')}"
    )


def current_minute(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // 60)


# ---------------------------------------------------------------- cache
class Cache:
    def __init__(self, url: str | None = None, client: Redis | None = None) -> None:
        self._client = client or Redis.from_url(
            url or get_settings().REDIS_URL,
            socket_connect_timeout=SOCKET_TIMEOUT_S,
            socket_timeout=SOCKET_TIMEOUT_S,
            retry_on_timeout=False,
        )
        self._down_until = 0.0

    @property
    def available(self) -> bool:
        return time.monotonic() >= self._down_until

    def _failed(self, op: str, key: str, exc: Exception) -> None:
        if self.available:  # log once per cool-down window
            log.warning(
                "redis_unavailable", extra={"op": op, "key": key.split(":", 1)[0], "error": repr(exc)}
            )
        self._down_until = time.monotonic() + COOLDOWN_S

    async def get_json(self, key: str) -> Any | None:
        if not self.available:
            return None
        try:
            raw = await self._client.get(key)
        except (RedisError, OSError) as exc:
            self._failed("get", key, exc)
            return None
        return None if raw is None else orjson.loads(raw)

    async def set_json(self, key: str, value: Any, ttl_s: int) -> bool:
        if not self.available:
            return False
        try:
            await self._client.set(key, orjson.dumps(value), ex=ttl_s)
        except (RedisError, OSError) as exc:
            self._failed("set", key, exc)
            return False
        return True

    async def get_many(self, keys: list[str]) -> list[Any | None]:
        """MGET: one round trip for many keys; all None when Redis is unavailable."""
        if not keys:
            return []
        if not self.available:
            return [None] * len(keys)
        try:
            raws = await self._client.mget(keys)
        except (RedisError, OSError) as exc:
            self._failed("mget", keys[0], exc)
            return [None] * len(keys)
        return [None if raw is None else orjson.loads(raw) for raw in raws]

    async def set_many(self, values: dict[str, Any], ttl_s: int) -> bool:
        """SET with the same TTL for many keys in one pipeline."""
        if not values:
            return True
        if not self.available:
            return False
        try:
            async with self._client.pipeline(transaction=False) as pipe:
                for key, value in values.items():
                    pipe.set(key, orjson.dumps(value), ex=ttl_s)
                await pipe.execute()
        except (RedisError, OSError) as exc:
            self._failed("mset", next(iter(values)), exc)
            return False
        return True

    async def delete(self, *keys: str) -> bool:
        if not keys:
            return True
        if not self.available:
            return False
        try:
            await self._client.delete(*keys)
        except (RedisError, OSError) as exc:
            self._failed("delete", keys[0], exc)
            return False
        return True

    async def try_lock(self, key: str, ttl_ms: int) -> bool | None:
        """SET key NX PX ttl_ms: True if acquired, False if held, None when Redis is unavailable."""
        if not self.available:
            return None
        try:
            return bool(await self._client.set(key, b"1", nx=True, px=ttl_ms))
        except (RedisError, OSError) as exc:
            self._failed("lock", key, exc)
            return None

    async def ping(self) -> bool:
        try:
            return bool(await self._client.ping())
        except (RedisError, OSError) as exc:
            self._failed("ping", "ping", exc)
            return False

    async def aclose(self) -> None:
        await self._client.aclose()

    # ------------------------------------------------------------ typed helpers
    async def get_crowd(self, route_id: str, stop_id: str, hour: int, daytype: DayType) -> Any | None:
        return await self.get_json(crowd_key(route_id, stop_id, hour, daytype))

    async def set_crowd(self, route_id: str, stop_id: str, hour: int, daytype: DayType, value: Any) -> bool:
        return await self.set_json(crowd_key(route_id, stop_id, hour, daytype), value, TTL["crowd"])

    async def get_safety(self, entity: str, hour: int) -> Any | None:
        return await self.get_json(safety_key(entity, hour))

    async def set_safety(self, entity: str, hour: int, value: Any) -> bool:
        return await self.set_json(safety_key(entity, hour), value, TTL["safety"])

    async def get_weather(self, city: str, when: datetime) -> Any | None:
        return await self.get_json(weather_key(city, when))

    async def set_weather(self, city: str, when: datetime, value: Any) -> bool:
        return await self.set_json(weather_key(city, when), value, TTL["weather"])

    async def get_partial(self, request_id: str) -> Any | None:
        return await self.get_json(partial_key(request_id))

    async def set_partial(self, request_id: str, value: Any) -> bool:
        return await self.set_json(partial_key(request_id), value, TTL["partial"])

    async def delete_partial(self, request_id: str) -> bool:
        return await self.delete(partial_key(request_id))

    async def get_journeys(self, request_id: str) -> Any | None:
        return await self.get_json(journeys_key(request_id))

    async def set_journeys(self, request_id: str, value: Any) -> bool:
        return await self.set_json(journeys_key(request_id), value, TTL["journeys"])

    async def get_geocode(self, query: str) -> Any | None:
        return await self.get_json(geocode_key(query))

    async def set_geocode(self, query: str, value: Any) -> bool:
        return await self.set_json(geocode_key(query), value, TTL["geocode"])

    async def incr_window(self, key: str, ttl_s: int) -> int:
        """Increment a counter that expires ttl_s after its first hit; 0 when Redis is unavailable."""
        if not self.available:
            return 0
        try:
            async with self._client.pipeline(transaction=True) as pipe:
                pipe.incr(key)
                pipe.expire(key, ttl_s, nx=True)
                count, _ = await pipe.execute()
        except (RedisError, OSError) as exc:
            self._failed("incr", key, exc)
            return 0
        return int(count)

    async def incr_rate(self, user_id: str, minute: int | None = None) -> int:
        """Count one call for the user in this minute; 0 when Redis is unavailable (fail open)."""
        return await self.incr_window(
            rate_key(user_id, current_minute() if minute is None else minute), TTL["rate"]
        )


_cache: Cache | None = None


def get_cache() -> Cache:
    global _cache
    if _cache is None:
        _cache = Cache()
    return _cache
