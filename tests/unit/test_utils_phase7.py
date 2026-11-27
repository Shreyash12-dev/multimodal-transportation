"""utils added in Phase 7: time helpers, polyline encode, PostGIS literals, sunset / night mode, i18n."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from app.utils import geo, i18n, sunset
from app.utils.time import IST, add_minutes, floor_to_minutes, local_hour, minutes_between

T = datetime(2026, 11, 12, 8, 29, 41, tzinfo=IST)


def test_minutes_between_and_add() -> None:
    assert minutes_between(T, T + timedelta(minutes=90)) == 90
    assert minutes_between(T, T - timedelta(seconds=30)) == -0.5
    assert add_minutes(T, 1.5) == T + timedelta(seconds=90)


@pytest.mark.parametrize(("step", "minute"), [(15, 15), (5, 25), (30, 0), (60, 0), (1, 29)])
def test_floor_to_minutes(step: int, minute: int) -> None:
    assert floor_to_minutes(T, step) == T.replace(minute=minute, second=0)


def test_floor_to_minutes_converts_to_ist_and_rejects_bad_steps() -> None:
    utc = datetime(2026, 11, 12, 2, 59, tzinfo=UTC)  # 08:29 IST
    assert floor_to_minutes(utc, 15).isoformat() == "2026-11-12T08:15:00+05:30"
    with pytest.raises(ValueError):
        floor_to_minutes(T, 7)
    with pytest.raises(ValueError):
        floor_to_minutes(T.replace(tzinfo=None), 15)


def test_local_hour() -> None:
    assert local_hour(datetime(2026, 11, 12, 20, 0, tzinfo=UTC)) == 1  # 01:30 IST next day


def test_encode_polyline_reference_example() -> None:
    pts = [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]  # Google's documented example
    assert geo.encode_polyline(pts) == "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
    assert geo.decode_polyline(geo.encode_polyline(pts)) == pts


def test_encode_decode_roundtrip_pune() -> None:
    pts = [(18.5913, 73.7389), (18.5601, 73.7802), (18.5293, 73.8568)]
    assert geo.decode_polyline(geo.encode_polyline(pts)) == pts


def test_polyline_length() -> None:
    pts = [(18.5913, 73.7389), (18.5293, 73.8568)]
    assert geo.polyline_length_m(pts) == pytest.approx(geo.haversine_m(*pts[0], *pts[1]))
    assert geo.polyline_length_m(pts[:1]) == 0


def test_ewkt_literals_put_lon_first() -> None:
    assert geo.ewkt_point(18.5913, 73.7389) == "SRID=4326;POINT(73.738900 18.591300)"
    assert geo.ewkt_linestring([(18.5, 73.8), (18.6, 73.9)]) == (
        "SRID=4326;LINESTRING(73.800000 18.500000, 73.900000 18.600000)"
    )
    assert geo.ewkt_linestring([(18.5, 73.8)]).count("73.800000 18.500000") == 2
    with pytest.raises(ValueError):
        geo.ewkt_linestring([])


def test_sunset_and_night_mode() -> None:
    day = date(2026, 11, 12)
    set_ = sunset.sunset("pune", day)
    assert set_.utcoffset() == timedelta(hours=5, minutes=30)
    assert (set_.hour, set_.minute // 10) == (17, 5)  # about 17:58 IST in November
    before, after = set_ - timedelta(minutes=5), set_ + timedelta(minutes=5)
    assert sunset.night_mode_active("pune", before) is False
    assert sunset.night_mode_active("pune", after) is True
    assert sunset.night_mode_active("pune", before, override=True) is True
    assert sunset.night_mode_active("pune", after, override=False) is False


def test_sunset_differs_by_city() -> None:
    day = date(2026, 6, 21)
    assert sunset.sunset("mumbai", day) > sunset.sunset("pune", day)  # Mumbai is further west


@pytest.mark.parametrize("lang", ["en", "hi", "mr"])
def test_i18n_has_every_warning_code(lang: str) -> None:
    from app.schemas.response import WARNING_CODES

    for code in WARNING_CODES:
        assert i18n.t(code, lang) != code
        assert i18n.MESSAGES[code][lang]


def test_i18n_fallbacks() -> None:
    assert i18n.t("estimate", "xx") == "estimate"  # unknown language -> English
    assert i18n.t("no_such_key", "hi") == "no_such_key"
    assert i18n.LANGUAGES == ("en", "hi", "mr")
