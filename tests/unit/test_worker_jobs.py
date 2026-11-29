"""Worker jobs with fakes: traffic corridors (D9), live buses (D8), weather archive (D6), nightly export
(crowd_feedback + anonymised route_choices), cache warm-up, retention, the schedule."""

from __future__ import annotations

import csv
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.clients import gtfs_rt
from app.clients.model_client import ModelResult
from app.core.config import get_settings
from app.data.reference import StaticReferenceData
from app.utils.geo import CITY_BBOX
from app.utils.time import IST
from tests.unit.test_booking_monitoring import trip_feed, vehicle_feed
from worker import jobs
from worker.main import WorkerSettings

NOW = datetime(2026, 11, 12, 8, 7, 30, tzinfo=IST)  # a Thursday


class FakeCache:
    def __init__(self) -> None:
        self.sets: list[tuple[dict[str, Any], int]] = []

    async def set_many(self, values: dict[str, Any], ttl_s: int) -> bool:
        self.sets.append((dict(values), ttl_s))
        return True

    async def get_many(self, keys: list[str]) -> list[Any]:
        return [None] * len(keys)


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def ctx(tmp_path: Path, **kw: Any) -> dict[str, Any]:
    return {"now": lambda: NOW, "raw_dir": str(tmp_path), "cache": FakeCache(), **kw}


# ---------------------------------------------------------------- traffic corridors (D9)
@pytest.fixture
def corridors(tmp_path: Path) -> Path:
    path = tmp_path / "corridors.json"
    path.write_text(
        json.dumps(
            {
                "cities": {
                    "pune": [
                        {"id": "PUN-C01", "name": "a", "from": [18.59, 73.73], "to": [18.50, 73.86]},
                        {"id": "PUN-C02", "name": "b", "from": [18.59, 73.73], "to": [18.53, 73.85]},
                    ]
                }
            }
        ),
        encoding="utf-8",
    )
    return path


async def test_traffic_poll_writes_one_row_per_corridor(
    tmp_path: Path, corridors: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "TRAFFIC_PROVIDER", "tomtom")
    monkeypatch.setattr(get_settings(), "TRAFFIC_API_KEY", "k")

    def tomtom(request: httpx.Request) -> httpx.Response:
        if "18.53" in request.url.path:
            return httpx.Response(500)  # this corridor fails: no row, the others still written
        return httpx.Response(
            200, json={"routes": [{"summary": {"travelTimeInSeconds": 2700, "lengthInMeters": 18350}}]}
        )

    http = httpx.AsyncClient(transport=httpx.MockTransport(tomtom))
    c = ctx(tmp_path, http=http, corridors_file=str(corridors))
    assert await jobs.traffic_poll_job(c) == {"pune": 1}
    await jobs.traffic_poll_job(c)
    got = rows(tmp_path / "traffic" / "traffic_pune_2026-11-12.csv")
    assert list(got[0]) == ["timestamp", "corridor_id", "api_eta_min", "distance_km"]
    assert got[0] == {
        "timestamp": "2026-11-12T08:07:00+05:30",
        "corridor_id": "PUN-C01",
        "api_eta_min": "45.0",
        "distance_km": "18.35",
    }
    assert len(got) == 2  # appended, one header


async def test_traffic_poll_without_a_key_writes_nothing(
    tmp_path: Path, corridors: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "TRAFFIC_API_KEY", "")
    out = await jobs.traffic_poll_job(ctx(tmp_path, corridors_file=str(corridors)))
    assert out == {"skipped": "no traffic provider key"} and not (tmp_path / "traffic").exists()


def test_corridor_config_has_10_to_20_per_city() -> None:
    cities = jobs.load_corridors()
    assert set(cities) == {"pune", "mumbai", "nashik"}
    for city, items in cities.items():
        assert 10 <= len(items) <= 20
        assert len({c["id"] for c in items}) == len(items)
        for c in items:
            assert len(c["from"]) == 2 and len(c["to"]) == 2 and c["from"] != c["to"]
            min_lon, min_lat, max_lon, max_lat = CITY_BBOX[city]
            for lat, lon in (c["from"], c["to"]):  # PUN-C03 starts 700 m west of the Pune box
                assert min_lat - 0.01 <= lat <= max_lat + 0.01, c["id"]
                assert min_lon - 0.01 <= lon <= max_lon + 0.01, c["id"]


async def test_weather_warm_up_covers_all_three_cities(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []

    async def fake_warm(names: Any, days: Any, cache: Any) -> int:
        seen.extend(names)
        return len(names) * len(days)

    monkeypatch.setattr(jobs, "warm_weather", fake_warm)
    assert await jobs.warm_weather_job(ctx(tmp_path)) == 6
    assert seen == ["pune", "mumbai", "nashik"]


async def test_traffic_poll_covers_all_three_cities(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_route(client: Any, q: Any) -> tuple[float, float]:
        return 20.0, 5.0

    monkeypatch.setattr(jobs, "provider_enabled", lambda: True)
    monkeypatch.setattr(jobs, "corridor_route", fake_route)
    written = await jobs.traffic_poll_job(ctx(tmp_path))  # the committed worker/corridors.json
    assert written == {city: len(items) for city, items in jobs.load_corridors().items()}
    assert {p.name.split("_")[1] for p in (tmp_path / "traffic").glob("*.csv")} == set(written)


# ---------------------------------------------------------------- live buses (D8)
async def test_live_bus_poll_writes_rows_and_live_delays(tmp_path: Path) -> None:
    def feeds(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-api-key") == "secret"
        if request.url.path.endswith("/vp"):
            return httpx.Response(200, content=vehicle_feed())
        return httpx.Response(200, content=trip_feed())

    feed = gtfs_rt.FeedConfig(
        "PMPML", "pune", "https://rt.test/vp", "https://rt.test/tu", headers={"x-api-key": "secret"}
    )
    broken = gtfs_rt.FeedConfig("OTHER", "pune", "https://down.test/vp")
    cache = FakeCache()

    def router(request: httpx.Request) -> httpx.Response:
        if request.url.host == "down.test":
            raise httpx.ConnectError("down", request=request)
        return feeds(request)

    c = ctx(
        tmp_path,
        http=httpx.AsyncClient(transport=httpx.MockTransport(router)),
        cache=cache,
        gtfs_rt_feeds=[feed, broken],
    )
    out = await jobs.live_bus_poll_job(c)
    assert out["PMPML"] == {"vehicles": 1, "delays": 2} and out["OTHER"]["error"] == "ConnectError"
    got = rows(tmp_path / "live_bus" / "live_bus_pmpml_2026-11-12.csv")
    assert (
        got[0]["vehicle_id"] == "MH12-1234" and got[0]["route_id"] == "PUN:125" and got[0]["lat"] == "18.593"
    )
    values, ttl = cache.sets[0]
    assert values["live:PUN:125_0810_01"]["delay_min"] == 12.0 and ttl == get_settings().LIVE_DELAY_TTL_S


async def test_live_bus_poll_off_without_feeds(tmp_path: Path) -> None:
    assert await jobs.live_bus_poll_job(ctx(tmp_path, gtfs_rt_feeds=[])) == {"skipped": "no GTFS_RT_FEEDS"}


# ---------------------------------------------------------------- weather archive (D6)
async def test_weather_archive_writes_yesterday_per_city(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_day(city: str, day: Any, client: Any) -> dict[str, dict[str, float]]:
        if city == "nashik":
            raise httpx.ConnectError("down")
        return {f"{day.isoformat()}T{h:02d}": {"rain_mm": 0.2 * h, "temp_c": 20.0 + h} for h in range(24)}

    monkeypatch.setattr(jobs, "_fetch_day", fake_day)
    out = await jobs.weather_archive_job(ctx(tmp_path))
    assert out == {"pune": 24, "mumbai": 24, "nashik": -1}
    got = rows(tmp_path / "weather" / "weather_pune_2026-11-11.csv")
    assert list(got[0]) == ["time", "precipitation_mm", "temperature_2m_c", "city", "lat", "lon"]
    assert got[8]["time"] == "2026-11-11T08:00:00+05:30" and got[8]["temperature_2m_c"] == "28.0"
    assert (await jobs.weather_archive_job(ctx(tmp_path)))["pune"] == 0  # never rewritten


# ---------------------------------------------------------------- nightly export
class FakeResult:
    def __init__(self, data: list[dict[str, Any]]) -> None:
        self.data = data

    def mappings(self) -> list[dict[str, Any]]:
        return self.data


class FakeConn:
    async def execute(self, sql: Any, params: dict[str, Any]) -> FakeResult:
        assert params["start"] == datetime(2026, 11, 11, tzinfo=IST)
        if "route_choices" in str(sql):
            return FakeResult(
                [
                    {
                        "chosen_journey_id": "j_001",
                        "rank_position": 1,
                        "weights": {
                            "time": 0.2,
                            "cost": 0.25,
                            "safety": 0.1,
                            "crowd": 0.15,
                            "walk": 0.2,
                            "on_time": 0.1,
                        },
                        "created_at": datetime(2026, 11, 11, 2, 15, tzinfo=IST) - timedelta(hours=0),
                    }
                ]
            )
        return FakeResult(
            [
                {
                    "city": "pune",
                    "route_id": "PUN:125",
                    "stop_id": "PUN:S_2231",
                    "time": datetime(2026, 11, 11, 8, 5, tzinfo=IST),
                    "crowd": "Standing",
                    "could_board": True,
                }
            ]
        )


async def test_nightly_export_writes_both_files_and_uploads(tmp_path: Path) -> None:
    @asynccontextmanager
    async def connect() -> Any:
        yield FakeConn()

    uploads: list[tuple[str, str, str]] = []

    def rclone(path: Path, remote: str, drive_dir: str) -> str:
        uploads.append((path.name, remote, drive_dir))
        return "skipped: rclone not installed"

    out = await jobs.nightly_export_job(ctx(tmp_path, db_connect=connect, rclone_copy=rclone))
    fb = rows(tmp_path / "crowd_feedback" / "crowd_feedback_2026-11-11.csv")
    assert list(fb[0]) == ["city", "route_id", "stop_id", "time", "crowd", "could_board"]
    assert fb[0]["crowd"] == "Standing" and fb[0]["could_board"] == "true"
    rc = rows(tmp_path / "app_usage" / "route_choices_2026-11-11.csv")
    assert list(rc[0]) == [
        "hour",
        "weekday",
        "chosen_journey_id",
        "rank_position",
        "w_time",
        "w_cost",
        "w_safety",
        "w_crowd",
        "w_walk",
        "w_on_time",
    ]
    assert rc[0]["hour"] == "2" and rc[0]["weekday"] == "2" and rc[0]["w_cost"] == "0.2500"
    assert "request_id" not in rc[0] and "user_id" not in rc[0]  # anonymised
    assert [u[0] for u in uploads] == ["crowd_feedback_2026-11-11.csv", "route_choices_2026-11-11.csv"]
    assert uploads[1][2] == "TravelAI/01_data/raw/app_usage/"
    assert out["crowd_feedback"]["rows"] == 1 and out["route_choices"]["rows"] == 1
    again = await jobs.nightly_export_job(ctx(tmp_path, db_connect=connect, rclone_copy=rclone))
    assert again["crowd_feedback"]["kept"] is True  # raw files are never rewritten


# ---------------------------------------------------------------- cache warm-up
WARM_ROWS = [
    {
        "route_id": "PUN:125",
        "stop_id": "PUN:S_1",
        "hour": h,
        "median_gap_min": 15.0,
        "city": "pune",
        "bus_type": None,
    }
    for h in (6, 9, 10)
]


class FakeModels:
    def __init__(self, used_stub: bool = False) -> None:
        self.used_stub = used_stub
        self.calls: list[tuple[str, int]] = []

    async def predict(
        self, model: str, items: list[dict[str, Any]], request_id: str | None = None
    ) -> ModelResult:
        self.calls.append((model, len(items)))
        out = [{"model_version": f"{model}-v1", "n": i} for i in range(len(items))]
        return ModelResult(model, out, [], self.used_stub, f"{model}-v1", 5)


async def no_weather(pairs: Any, cache: Any) -> dict[Any, Any]:
    return {}


async def test_cache_warmup_skips_stub_models(tmp_path: Path) -> None:
    out = await jobs.cache_warmup_job(ctx(tmp_path, models=FakeModels(), warm_rows=WARM_ROWS))
    assert out["crowd"].startswith("skipped") and out["safety"].startswith("skipped")


async def test_cache_warmup_caches_real_answers_until_the_end_of_each_hour(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "USE_STUB_CROWD", False)
    monkeypatch.setattr(get_settings(), "USE_STUB_SAFETY", False)
    cache, models = FakeCache(), FakeModels()
    c = ctx(
        tmp_path,
        cache=cache,
        models=models,
        warm_rows=WARM_ROWS,
        reference=StaticReferenceData(),
        weather=no_weather,
    )
    out = await jobs.cache_warmup_job(c)
    assert out == {
        "crowd": {"items": 2, "cached": 2},
        "safety": {"items": 2, "cached": 2},
    }  # 06:00 already past
    assert models.calls == [("crowd", 2), ("safety", 2)]
    keys = {k: ttl for values, ttl in cache.sets for k in values}
    assert set(keys) == {
        "crowd:PUN:125:PUN:S_1:9:weekday",
        "crowd:PUN:125:PUN:S_1:10:weekday",
        "safety:PUN:S_1:9",
        "safety:PUN:S_1:10",
    }
    assert keys["crowd:PUN:125:PUN:S_1:9:weekday"] == int(
        (datetime(2026, 11, 12, 10, 0, tzinfo=IST) - NOW).total_seconds()
    )


async def test_cache_warmup_never_caches_a_stub_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "USE_STUB_CROWD", False)
    cache = FakeCache()
    c = ctx(
        tmp_path,
        cache=cache,
        models=FakeModels(used_stub=True),
        warm_rows=WARM_ROWS,
        reference=StaticReferenceData(),
        weather=no_weather,
    )
    out = await jobs.cache_warmup_job(c)
    assert out["crowd"] == {"items": 2, "cached": 0} and cache.sets == []


# ---------------------------------------------------------------- retention and schedule
async def test_retention_job(tmp_path: Path) -> None:
    async def fake() -> dict[str, int]:
        return {"plan_results": 3, "plan_requests": 1}

    assert await jobs.retention_job(ctx(tmp_path, run_retention=fake)) == {
        "plan_results": 3,
        "plan_requests": 1,
    }


def test_schedule() -> None:
    crons = {j.name.removeprefix("cron:"): j for j in WorkerSettings.cron_jobs}
    assert set(crons) == {
        "warm_weather_job",
        "weather_archive_job",
        "traffic_poll_job",
        "live_bus_poll_job",
        "monitoring_sweep_job",
        "nightly_export_job",
        "retention_job",
        "cache_warmup_job",
        "purge_voice_media_job",
    }
    assert crons["traffic_poll_job"].minute == {0, 15, 30, 45}
    assert crons["monitoring_sweep_job"].minute == set(range(0, 60, 2))
    assert crons["nightly_export_job"].hour == {2}
    assert WorkerSettings.timezone == IST
    assert all(j.coroutine in WorkerSettings.functions for j in WorkerSettings.cron_jobs)


def test_append_csv(tmp_path: Path) -> None:
    path = tmp_path / "x" / "f.csv"
    assert jobs.append_csv(path, ("a", "b"), []) == 0 and not path.exists()
    jobs.append_csv(path, ("a", "b"), [{"a": 1, "b": 2}])
    jobs.append_csv(path, ("a", "b"), [{"a": 3, "b": 4, "c": 5}])
    assert path.read_text(encoding="utf-8").splitlines() == ["a,b", "1,2", "3,4"]
