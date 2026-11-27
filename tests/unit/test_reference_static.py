"""ReferenceData without a database: StaticReferenceData answers and DbReferenceData failure handling."""

from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.data.headways import HeadwayRow
from app.data.holidays import HolidayEvent
from app.data.reference import DbReferenceData, StaticReferenceData, _point_to_line_m
from app.utils.geo import haversine_m

LINE = [(18.5300, 73.8500), (18.5300, 73.8520)]


def test_point_to_line_distance() -> None:
    assert _point_to_line_m((18.5301, 73.8510), LINE) == pytest.approx(11.1, abs=0.3)  # beside the middle
    beyond = (18.5300, 73.8530)
    assert _point_to_line_m(beyond, LINE) == pytest.approx(haversine_m(*beyond, *LINE[1]), rel=0.01)
    assert _point_to_line_m((18.53, 73.85), LINE[:1]) == 0


async def test_static_reference_answers() -> None:
    ref = StaticReferenceData(
        events=[HolidayEvent(dt.date(2026, 11, 10), "public_holiday", "Diwali", "festival_major")],
        headway_rows=[HeadwayRow("PUN:125", "PUN:S_1", 8, "weekday", 12.0)],
        route_bus_types={"PUN:125": "ac"},
        auto_stands=[(18.5310, 73.8510)],
        features=[("kerb", {"kerb": "lowered"}, 18.5301, 73.8510), ("shop", {}, 18.5301, 73.8510)],
        stops={"PUN:S_1": (18.53, 73.85)},
    )
    assert (await ref.calendar()).is_holiday(dt.date(2026, 11, 10))
    assert len(await ref.headways(["PUN:125"])) == 1 and len(await ref.headways(["PUN:9"])) == 0
    assert await ref.bus_types(["PUN:125", "PUN:9"]) == {"PUN:125": "ac"}
    (d,) = await ref.auto_stand_distances([(18.5300, 73.8510)])
    assert d == pytest.approx(111, abs=1)
    (found,) = await ref.walk_features([LINE])
    assert [f.kind for f in found] == ["kerb"]  # only accessibility kinds
    assert await ref.stop_points(["PUN:S_1", "PUN:S_9"]) == {"PUN:S_1": (18.53, 73.85)}
    assert await StaticReferenceData().auto_stand_distances([(18.53, 73.85)]) == [None]


async def test_db_timeout_returns_empty_without_cool_down() -> None:
    @contextlib.asynccontextmanager
    async def slow() -> AsyncIterator[Any]:
        await asyncio.sleep(1)
        yield None

    ref = DbReferenceData(sessions=slow, timeout_s=0.02)
    assert await ref.auto_stand_distances([(18.53, 73.85)]) == [None]
    assert ref._down_until == 0.0  # slow is not down: the next request tries again


async def test_db_error_cools_down_and_warm_up_reports_failure() -> None:
    calls = 0

    @contextlib.asynccontextmanager
    async def broken() -> AsyncIterator[Any]:
        nonlocal calls
        calls += 1
        raise ConnectionError("db down")
        yield  # pragma: no cover

    ref = DbReferenceData(sessions=broken)
    assert await ref.warm_up() is False
    assert await ref.walk_features([LINE]) == [[]]
    assert calls == 1  # the second call is skipped during the cool-down
