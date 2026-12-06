"""Cache keys/TTLs (Backend Guide §5) and graceful degradation when Redis is down."""

from __future__ import annotations

import time
from datetime import datetime

from app.data import cache as c
from app.utils.time import IST


def test_keys_match_backend_guide() -> None:
    assert c.crowd_key("PUN:125", "PUN:S_2231", 8, "weekday") == "crowd:PUN:125:PUN:S_2231:8:weekday"
    assert c.safety_key("PUN:S_2231", 22) == "safety:PUN:S_2231:22"
    assert c.weather_key("pune", datetime(2026, 11, 12, 8, 45, tzinfo=IST)) == "weather:pune:2026-11-12T08"
    assert c.partial_key("r_8f21") == "partial:r_8f21"
    assert c.journeys_key("r_8f21") == "journeys:r_8f21"
    assert c.geocode_key("  Near   DAGDUSHETH ") == "geocode:near dagdusheth"
    assert c.rate_key("u_102", 29_000_000) == "rate:u_102:29000000"


def test_ttls() -> None:
    assert c.TTL == {
        "crowd": 3600,
        "safety": 21600,
        "weather": 3600,
        "partial": 600,
        "journeys": 7200,
        "geocode": 86400,
        "rate": 60,
        "routes": 120,  # (+) a complete route search, for re-plans
    }
    key = c.routes_key({"origin": {"lat": 18.5913, "lon": 73.7389}, "max_results": 30})
    assert key.startswith("routes:") and "18.5913" not in key  # hashed: no place in the key name
    assert key == c.routes_key({"max_results": 30, "origin": {"lon": 73.7389, "lat": 18.5913}})


def test_normalise_query_devanagari_and_width() -> None:
    assert c.normalise_query("दगडूशेठ  गणपती") == "दगडूशेठ गणपती"
    assert c.normalise_query("ＣＯＥＰ") == "coep"  # full-width -> ASCII (NFKC)


def test_day_type() -> None:
    assert c.day_type(datetime(2026, 11, 10, 9, tzinfo=IST)) == "weekday"
    assert c.day_type(datetime(2026, 11, 7, 9, tzinfo=IST)) == "saturday"
    assert c.day_type(datetime(2026, 11, 8, 9, tzinfo=IST)) == "sunday"
    assert c.day_type(datetime(2026, 11, 10, 9, tzinfo=IST), is_holiday=True) == "holiday"


async def test_redis_down_degrades_to_cache_miss() -> None:
    cache = c.Cache(url="redis://127.0.0.1:1/0")  # nothing listens on port 1
    start = time.perf_counter()
    assert await cache.get_partial("r_x") is None
    first = time.perf_counter() - start
    assert not cache.available  # cool-down started
    start = time.perf_counter()
    assert await cache.set_crowd("PUN:1", "PUN:S_1", 8, "weekday", {"load_pct": 50}) is False
    assert await cache.incr_rate("u_1") == 0
    assert await cache.get_geocode("coep") is None
    skipped = time.perf_counter() - start
    await cache.aclose()
    assert first < 1.0
    assert skipped < 0.01  # skipped without touching the network during the cool-down
