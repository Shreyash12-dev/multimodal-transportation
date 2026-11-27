"""weather_client (Open-Meteo, weather:{city}:{hour}, dry 27 °C default) and traffic_client (TomTom / HERE,
corridor + 15-minute cache, distance x hour-speed fallback with traffic_unavailable)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Any

import httpx
import pytest
import respx

from app.clients import traffic_client, weather_client
from app.clients.traffic_client import RoadQuery, fallback_eta_min, road_etas
from app.clients.weather_client import DEFAULT_WEATHER, hour_key, parse_hourly, weather_for
from app.core.config import get_settings
from app.stubs.eta_stub import FALLBACK_SPEED
from app.utils.time import IST

T = datetime(2026, 11, 12, 8, 20, tzinfo=IST)


class FakeCache:
    def __init__(self) -> None:
        self.store: dict[str, Any] = {}
        self.ttls: dict[str, int] = {}

    async def get_many(self, keys: list[str]) -> list[Any]:
        return [self.store.get(k) for k in keys]

    async def set_many(self, values: dict[str, Any], ttl_s: int) -> bool:
        self.store.update(values)
        self.ttls.update(dict.fromkeys(values, ttl_s))
        return True


def open_meteo_day(day: str = "2026-11-12", rain_at_8: float = 2.5) -> dict[str, Any]:
    times = [f"{day}T{h:02d}:00" for h in range(24)]
    return {
        "hourly": {
            "time": times,
            "temperature_2m": [20.0 + h * 0.5 for h in range(24)],
            "precipitation": [rain_at_8 if h == 8 else 0.0 for h in range(24)],
        }
    }


@pytest.fixture(autouse=True)
def _enabled(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    s = get_settings()
    monkeypatch.setattr(s, "WEATHER_ENABLED", True)
    monkeypatch.setattr(s, "WEATHER_API_KEY", "")
    monkeypatch.setattr(s, "TRAFFIC_PROVIDER", "tomtom")
    monkeypatch.setattr(s, "TRAFFIC_API_KEY", "")
    monkeypatch.setattr(s, "WEATHER_TIMEOUT_MS", 2000)
    monkeypatch.setattr(s, "TRAFFIC_TIMEOUT_MS", 2000)
    weather_client.reset_cooldown()
    yield
    weather_client.reset_cooldown()


# ---------------------------------------------------------------- weather
def test_parse_hourly_skips_missing_values() -> None:
    body = {
        "hourly": {
            "time": ["2026-11-12T00:00", "2026-11-12T01:00"],
            "temperature_2m": [21.04, None],
            "precipitation": [-0.1, 0.4],
        }
    }
    assert parse_hourly(body) == {"2026-11-12T00": {"rain_mm": 0.0, "temp_c": 21.0}}


@respx.mock
async def test_one_call_per_city_day_fills_every_hour_in_the_cache() -> None:
    route = respx.get(get_settings().WEATHER_URL).mock(
        return_value=httpx.Response(200, json=open_meteo_day())
    )
    cache = FakeCache()
    out = await weather_for([("pune", T), ("pune", T.replace(hour=9)), ("pune", T.replace(minute=50))], cache)
    assert route.call_count == 1
    params = route.calls.last.request.url.params
    assert (params["latitude"], params["longitude"]) == (
        "18.5204",
        "73.8567",
    )  # the city centre, never a user
    assert (params["start_date"], params["end_date"], params["timezone"]) == (
        "2026-11-12",
        "2026-11-12",
        "Asia/Kolkata",
    )
    assert out[hour_key("pune", T)].weather == {"rain_mm": 2.5, "temp_c": 24.0}
    assert out[hour_key("pune", T)].source == "api"
    assert len(out) == 2  # 08:20 and 08:50 share the hour
    assert len(cache.store) == 24 and set(cache.ttls.values()) == {3600}
    assert "weather:pune:2026-11-12T08" in cache.store

    again = await weather_for([("pune", T)], cache)
    assert route.call_count == 1 and again[hour_key("pune", T)].source == "cache"


@respx.mock
async def test_failure_gives_dry_27_not_cached_and_cools_down() -> None:
    route = respx.get(get_settings().WEATHER_URL).mock(return_value=httpx.Response(400, json={"error": True}))
    cache = FakeCache()
    out = await weather_for([("pune", T)], cache)
    assert out[hour_key("pune", T)].weather == DEFAULT_WEATHER == {"rain_mm": 0.0, "temp_c": 27.0}
    assert out[hour_key("pune", T)].is_default
    assert cache.store == {}
    await weather_for([("pune", T)], cache)
    assert route.call_count == 1  # skipped during the cool-down


@respx.mock
async def test_timeout_gives_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "WEATHER_TIMEOUT_MS", 1)
    respx.get(get_settings().WEATHER_URL).mock(side_effect=httpx.ConnectTimeout("slow"))
    assert (await weather_client.get_weather("mumbai", T)).is_default


async def test_disabled_never_calls_out(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "WEATHER_ENABLED", False)
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get(get_settings().WEATHER_URL)
        out = await weather_client.get_weather("nashik", T)
    assert out.is_default and route.call_count == 0


@respx.mock
async def test_api_key_is_sent_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "WEATHER_API_KEY", "k123")
    route = respx.get(get_settings().WEATHER_URL).mock(
        return_value=httpx.Response(200, json=open_meteo_day())
    )
    await weather_client.get_weather("pune", T)
    assert route.calls.last.request.url.params["apikey"] == "k123"


# ---------------------------------------------------------------- traffic
def q(**kw: Any) -> RoadQuery:
    base: dict[str, Any] = {
        "city": "pune",
        "vehicle": "auto",
        "from_lat": 18.59131,
        "from_lon": 73.73892,
        "to_lat": 18.52934,
        "to_lon": 73.85681,
        "depart": T,
        "distance_km": 15.6,
    }
    return RoadQuery(**{**base, **kw})


def test_fallback_is_distance_over_hour_speed() -> None:
    assert fallback_eta_min("auto", "pune", 15.6, T) == round(15.6 / FALLBACK_SPEED["auto"]["peak"] * 60, 1)
    night = T.replace(hour=23)
    assert fallback_eta_min("cab", "pune", 10, night) == round(10 / FALLBACK_SPEED["cab"]["night"] * 60, 1)
    assert fallback_eta_min("auto", "pune", 10, T, is_holiday=True) == round(
        10 / FALLBACK_SPEED["auto"]["offpeak"] * 60, 1
    )


async def test_without_a_key_every_leg_uses_the_fallback() -> None:
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get(url__startswith=traffic_client.TOMTOM_URL)
        batch = await road_etas([q(), q(vehicle="cab")])
    assert route.call_count == 0
    assert [r.source for r in batch.results] == ["fallback", "fallback"]
    assert batch.warnings == ["traffic_unavailable"]


@respx.mock
async def test_tomtom_answer_is_used_and_cached_per_corridor_slot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "TRAFFIC_API_KEY", "tt")
    route = respx.get(url__startswith=traffic_client.TOMTOM_URL).mock(
        return_value=httpx.Response(200, json={"routes": [{"summary": {"travelTimeInSeconds": 2520}}]})
    )
    cache = FakeCache()
    batch = await road_etas([q()], cache)
    assert batch.results[0].api_eta_min == 42.0 and batch.results[0].source == "api"
    assert batch.warnings == []
    req = route.calls.last.request
    assert "18.5913,73.7389:18.5293,73.8568" in req.url.path  # 4 decimals only
    assert req.url.params["traffic"] == "true" and req.url.params["key"] == "tt"
    assert "departAt" not in req.url.params  # 2026-11-12 is in the past for the API: current traffic
    assert list(cache.store) == ["traffic:18.591,73.739:18.529,73.857:2026-11-12T08:15"]
    assert set(cache.ttls.values()) == {900}

    again = await road_etas([q(depart=T.replace(minute=29))], cache)  # same 08:15 slot, same corridor
    assert route.call_count == 1 and again.results[0].source == "cache"


@respx.mock
async def test_future_departure_is_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "TRAFFIC_API_KEY", "tt")
    route = respx.get(url__startswith=traffic_client.TOMTOM_URL).mock(
        return_value=httpx.Response(200, json={"routes": [{"summary": {"travelTimeInSeconds": 600}}]})
    )
    later = datetime(2099, 1, 5, 9, 0, tzinfo=IST)
    await road_etas([q(depart=later)])
    assert route.calls.last.request.url.params["departAt"] == "2099-01-05T09:00:00+05:30"


@respx.mock
async def test_here_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "TRAFFIC_PROVIDER", "here")
    monkeypatch.setattr(get_settings(), "TRAFFIC_API_KEY", "hk")
    route = respx.get(traffic_client.HERE_URL).mock(
        return_value=httpx.Response(
            200,
            json={"routes": [{"sections": [{"summary": {"duration": 600}}, {"summary": {"duration": 300}}]}]},
        )
    )
    batch = await road_etas([q()])
    assert batch.results[0].api_eta_min == 15.0
    params = route.calls.last.request.url.params
    assert (params["origin"], params["destination"], params["apikey"]) == (
        "18.5913,73.7389",
        "18.5293,73.8568",
        "hk",
    )


@respx.mock
async def test_api_error_falls_back_with_warning_and_is_not_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "TRAFFIC_API_KEY", "tt")
    respx.get(url__startswith=traffic_client.TOMTOM_URL).mock(return_value=httpx.Response(403))
    cache = FakeCache()
    batch = await road_etas([q()], cache)
    assert batch.results[0].source == "fallback"
    assert batch.warnings == ["traffic_unavailable"]
    assert cache.store == {}


@respx.mock
async def test_bad_body_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "TRAFFIC_API_KEY", "tt")
    respx.get(url__startswith=traffic_client.TOMTOM_URL).mock(
        return_value=httpx.Response(200, json={"routes": []})
    )
    batch = await road_etas([q()])
    assert batch.results[0].source == "fallback"


async def test_empty_batch() -> None:
    batch = await road_etas([])
    assert batch.results == [] and batch.warnings == []


# ---------------------------------------------------------------- slow fetches and the worker warm-up
async def test_slow_fetch_returns_default_now_and_fills_the_cache_in_the_background(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    monkeypatch.setattr(get_settings(), "WEATHER_TIMEOUT_MS", 30)
    calls = 0

    async def slow(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.2)
        return httpx.Response(200, json=open_meteo_day())

    client = httpx.AsyncClient(transport=httpx.MockTransport(slow))
    cache = FakeCache()
    first = await weather_for([("pune", T)], cache, client)
    second = await weather_for([("pune", T)], cache, client)  # joins the same in-flight fetch
    assert first[hour_key("pune", T)].is_default and second[hour_key("pune", T)].is_default
    await asyncio.gather(*list(weather_client._inflight.values()))
    assert calls == 1
    assert cache.store["weather:pune:2026-11-12T08"] == {"rain_mm": 2.5, "temp_c": 24.0}
    third = await weather_for([("pune", T)], cache, client)
    assert third[hour_key("pune", T)].source == "cache"


@respx.mock
async def test_warm_weather_caches_every_city_day() -> None:
    import datetime as dt

    route = respx.get(get_settings().WEATHER_URL).mock(
        side_effect=lambda request: httpx.Response(200, json=open_meteo_day(request.url.params["start_date"]))
    )
    cache = FakeCache()
    days = (dt.date(2026, 11, 12), dt.date(2026, 11, 13))
    assert await weather_client.warm_weather(("pune", "mumbai", "nashik"), days, cache) == 6
    assert route.call_count == 6
    assert "weather:nashik:2026-11-13T23" in cache.store and len(cache.store) == 6 * 24


async def test_warm_weather_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "WEATHER_ENABLED", False)
    assert await weather_client.warm_weather(("pune",), (T.date(),), FakeCache()) == 0


def test_worker_schedules_the_weather_warm_up() -> None:
    from worker.main import WorkerSettings, warm_weather_job

    assert warm_weather_job in WorkerSettings.functions
    jobs = {job.name: job for job in WorkerSettings.cron_jobs}
    job = jobs["cron:warm_weather_job"]
    assert job.minute == {0} and job.run_at_startup is True  # hourly (Phase 10 weather poller)
