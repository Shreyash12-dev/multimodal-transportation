"""Cache against a real Redis (marker needs_services): round trip, TTLs, rate counter."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

import pytest

from app.core.config import get_settings
from app.data.cache import TTL, Cache, geocode_key, partial_key

pytestmark = pytest.mark.needs_services


@pytest.fixture
async def cache() -> AsyncIterator[Cache]:
    cache = Cache(url=get_settings().REDIS_URL)
    if not await cache.ping():
        await cache.aclose()
        pytest.skip("Redis not reachable at REDIS_URL")
    yield cache
    await cache.aclose()


async def test_round_trip_and_ttls(cache: Cache) -> None:
    rid = f"r_t{uuid.uuid4().hex[:8]}"
    parse = {"origin": None, "destination": {"name": "COEP"}, "weights": {"time": 0.2}}
    assert await cache.set_partial(rid, parse)
    assert await cache.get_partial(rid) == parse
    ttl = await cache._client.ttl(partial_key(rid))
    assert TTL["partial"] - 5 <= ttl <= TTL["partial"]
    assert await cache.delete_partial(rid)
    assert await cache.get_partial(rid) is None

    q = f"Near Dagdusheth {uuid.uuid4().hex[:6]}"
    assert await cache.set_geocode(q, [{"name": "Dagdusheth", "lat": 18.5164, "lon": 73.8561}])
    assert (await cache.get_geocode(q.upper()))[0]["name"] == "Dagdusheth"  # normalised key
    assert await cache._client.ttl(geocode_key(q)) > TTL["geocode"] - 5
    await cache.delete(geocode_key(q))


async def test_rate_counter(cache: Cache) -> None:
    user = f"u_{uuid.uuid4().hex[:8]}"
    counts = [await cache.incr_rate(user, minute=1) for _ in range(3)]
    assert counts == [1, 2, 3]
    assert await cache.incr_rate(user, minute=2) == 1
    assert 0 < await cache._client.ttl(f"rate:{user}:1") <= TTL["rate"]
