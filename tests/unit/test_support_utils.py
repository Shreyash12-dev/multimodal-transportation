"""Phase 6 pure helpers: JWT, OTP hash, signed media links, audio checks, media store, geocoder parsing,
service area, config/presets, feedback export CSV. No database or Redis needed."""

from __future__ import annotations

import io
import os
import struct
import time
import wave
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from app.clients import geocoder
from app.core.config import Settings, get_settings
from app.core.security import (
    InvalidMediaLink,
    InvalidToken,
    create_token,
    decode_token,
    hash_otp,
    otp_matches,
    sign_media_path,
    verify_media_token,
)
from app.data import media
from app.schemas.common import NIGHT_WEIGHTS, SLIDER_PRESETS, Weights
from app.utils.audio import AudioError, inspect, sniff
from app.utils.geo import city_containing


# ---------------------------------------------------------------- fixtures / builders
def make_wav(seconds: float, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))
    return buf.getvalue()


def _box(btype: bytes, body: bytes) -> bytes:
    return struct.pack(">I4s", 8 + len(body), btype) + body


def make_m4a(seconds: float, *, version: int = 0, moov_last: bool = False) -> bytes:
    timescale = 44100
    if version == 1:
        mvhd = bytes([1, 0, 0, 0]) + struct.pack(">QQIQ", 0, 0, timescale, int(seconds * timescale))
    else:
        mvhd = bytes([0, 0, 0, 0]) + struct.pack(">IIII", 0, 0, timescale, int(seconds * timescale))
    mvhd += b"\x00" * 80
    ftyp = _box(b"ftyp", b"M4A " + b"\x00\x00\x02\x00" + b"M4A isom")
    moov = _box(b"moov", _box(b"mvhd", mvhd))
    mdat = _box(b"mdat", b"\x00" * 64)
    return ftyp + (mdat + moov if moov_last else moov + mdat)


# ---------------------------------------------------------------- JWT
def test_access_token_lasts_15_minutes() -> None:
    token, claims = create_token("u_abc", "access")
    assert claims.exp - claims.iat == 15 * 60
    decoded = decode_token(token, "access")
    assert decoded.sub == "u_abc" and decoded.jti == claims.jti


def test_refresh_token_is_not_an_access_token() -> None:
    token, _ = create_token("u_abc", "refresh")
    with pytest.raises(InvalidToken):
        decode_token(token, "access")
    assert decode_token(token, "refresh").type == "refresh"


def test_expired_and_tampered_tokens_rejected() -> None:
    old, _ = create_token("u_abc", "access", now=datetime.now(UTC) - timedelta(hours=1))
    with pytest.raises(InvalidToken, match=r"(?i)expired"):
        decode_token(old, "access")
    good, _ = create_token("u_abc", "access")
    head, payload, sig = good.split(".")
    with pytest.raises(InvalidToken):
        decode_token(f"{head}.{payload}.{sig[:-2]}xx", "access")
    with pytest.raises(InvalidToken):
        decode_token("not-a-jwt", "access")


STRONG = "x" * 40
PROD = {
    "APP_ENV": "prod",
    "JWT_SECRET": STRONG,
    "SERVICE_TOKEN": STRONG,
    "PHONE_HASH_SECRET": STRONG,
    "DATABASE_URL": "postgresql+psycopg://travel:Str0ng-db-pass@postgres:5432/travel",
    "CORS_ORIGINS": "https://app.example.test",
    "PUBLIC_BASE_URL": "https://api.example.test",
    "DEMO_MODE": False,
}


def test_prod_rejects_dev_secrets() -> None:
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(_env_file=None, APP_ENV="prod")  # type: ignore[call-arg]
    s = Settings(_env_file=None, **PROD)  # type: ignore[arg-type]
    assert s.APP_ENV == "prod" and s.CORS_ORIGINS == ["https://app.example.test"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"JWT_SECRET": "change-me-" + "y" * 40}, "JWT_SECRET"),
        ({"DATABASE_URL": "postgresql+psycopg://travel:travel@postgres:5432/travel"}, "database password"),
        ({"CORS_ORIGINS": "*"}, "CORS_ORIGINS"),
        ({"CORS_ORIGINS": "http://localhost:8082"}, "CORS_ORIGINS"),
        ({"PUBLIC_BASE_URL": "http://api.example.test"}, "PUBLIC_BASE_URL"),
        ({"DEMO_MODE": True}, "ALLOW_DEMO_IN_PROD"),
        ({"DEMO_MODE": True, "ALLOW_DEMO_IN_PROD": True}, "DEMO_OTP"),
        ({"DEMO_MODE": True, "ALLOW_DEMO_IN_PROD": True, "DEMO_OTP": "4821"}, "DEMO_OTP"),
    ],
)
def test_prod_rejects_development_settings(change: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        Settings(_env_file=None, **{**PROD, **change})


def test_prod_demo_needs_an_explicit_choice_and_its_own_code() -> None:
    s = Settings(  # type: ignore[arg-type]
        _env_file=None, **{**PROD, "DEMO_MODE": True, "ALLOW_DEMO_IN_PROD": True, "DEMO_OTP": "48213977"}
    )
    assert s.DEMO_MODE


def test_lang_health_url_from_asr_url() -> None:
    s = Settings(_env_file=None, ASR_URL="http://lang-service:9100/asr")  # type: ignore[call-arg]
    assert s.lang_service_health_url == "http://lang-service:9100/health"


# ---------------------------------------------------------------- OTP
def test_otp_hash_is_keyed_and_bound_to_phone() -> None:
    h = hash_otp("phonehash1", "123456")
    assert "123456" not in h and len(h) == 64
    assert otp_matches("phonehash1", "123456", h)
    assert not otp_matches("phonehash1", "123457", h)
    assert not otp_matches("phonehash2", "123456", h)


# ---------------------------------------------------------------- signed media links
def test_media_link_round_trip_and_expiry() -> None:
    now = int(time.time())
    token = sign_media_path("voice/u_1/" + "a" * 32 + ".wav", now + 60)
    assert verify_media_token(token, now=now) == "voice/u_1/" + "a" * 32 + ".wav"
    with pytest.raises(InvalidMediaLink) as exc:
        verify_media_token(token, now=now + 61)
    assert exc.value.expired


@pytest.mark.parametrize(
    "mutate", [lambda t: t[:-1] + ("A" if t[-1] != "A" else "B"), lambda t: "x" + t, str.upper]
)
def test_media_link_tampering_rejected(mutate: object) -> None:
    token = sign_media_path("voice/u_1/" + "b" * 32 + ".m4a", int(time.time()) + 60)
    with pytest.raises(InvalidMediaLink):
        verify_media_token(mutate(token))  # type: ignore[operator]
    with pytest.raises(InvalidMediaLink):
        verify_media_token("no-dot-here")


# ---------------------------------------------------------------- audio
def test_wav_duration() -> None:
    info = inspect(make_wav(2.5))
    assert info.kind == "wav" and info.content_type == "audio/wav"
    assert info.duration_s == pytest.approx(2.5, abs=0.01)


@pytest.mark.parametrize("version", [0, 1])
@pytest.mark.parametrize("moov_last", [False, True])
def test_m4a_duration(version: int, moov_last: bool) -> None:
    info = inspect(make_m4a(12.0, version=version, moov_last=moov_last))
    assert info.kind == "m4a" and info.content_type == "audio/mp4"
    assert info.duration_s == pytest.approx(12.0, abs=0.01)


def test_not_audio() -> None:
    assert sniff(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20) is None
    with pytest.raises(AudioError):
        inspect(b"hello world, definitely not audio")
    with pytest.raises(AudioError):
        inspect(b"RIFF\x00\x00\x00\x00WAVE")  # no chunks
    with pytest.raises(AudioError):
        inspect(_box(b"ftyp", b"M4A \x00\x00\x02\x00"))  # no moov


# ---------------------------------------------------------------- media store
@pytest.fixture
def media_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "MEDIA_DIR", str(tmp_path))
    return tmp_path


def test_media_save_resolve_delete(media_dir: Path) -> None:
    rel = media.save_voice("u_abc123", "wav", b"RIFFdata")
    assert media.resolve(rel) == (media_dir / rel).resolve()
    url, expires = media.signed_url(rel)
    assert url.startswith(get_settings().PUBLIC_BASE_URL.rstrip("/") + "/media/")
    assert expires.utcoffset() == timedelta(hours=5, minutes=30)
    assert media.resolve("../etc/passwd") is None
    assert media.resolve("voice/u_abc123/../../secret.wav") is None
    assert media.delete_user_media("u_abc123") == 1
    assert media.resolve(rel) is None


def test_media_purge_after_24h(media_dir: Path) -> None:
    old = media.save_voice("u_old", "wav", b"x")
    new = media.save_voice("u_new", "m4a", b"y")
    two_days = time.time() - 2 * 86400
    os.utime(media_dir / old, (two_days, two_days))
    assert media.purge_voice_media() == 1
    assert media.resolve(old) is None and media.resolve(new) is not None
    assert not (media_dir / "voice" / "u_old").exists()


def test_tts_files_are_signed_purged_and_deleted_with_the_user(media_dir: Path) -> None:
    rel = media.save_tts("u_abc123", b"RIFFtts")
    assert rel.startswith("tts/u_abc123/") and rel.endswith(".wav") and media.resolve(rel) is not None
    voice = media.save_voice("u_abc123", "wav", b"RIFFv")
    assert media.delete_user_media("u_abc123") == 2  # Delete my data removes voice and TTS files
    assert media.resolve(rel) is None and media.resolve(voice) is None
    old = media.save_tts("u_old", b"RIFF")
    two_days = time.time() - 2 * 86400
    os.utime(media_dir / old, (two_days, two_days))
    assert media.purge_voice_media() == 1 and media.resolve(old) is None
    with pytest.raises(ValueError):
        media.save_voice("u_x", "wav", b"x", "../etc")


def test_save_voice_rejects_bad_user_id(media_dir: Path) -> None:
    with pytest.raises(ValueError):
        media.save_voice("../u_x", "wav", b"x")


# ---------------------------------------------------------------- service area, weights
@pytest.mark.parametrize(
    ("lat", "lon", "city"),
    [
        (18.5293, 73.8568, "pune"),
        (19.0760, 72.8777, "mumbai"),
        (19.9975, 73.7898, "nashik"),
        (28.6139, 77.2090, None),  # Delhi
        (18.80, 73.40, None),  # between Pune and Mumbai
    ],
)
def test_city_containing(lat: float, lon: float, city: str | None) -> None:
    assert city_containing(lat, lon) == city


def test_presets_and_night_profile_are_valid_weights() -> None:
    assert set(SLIDER_PRESETS) == {"cheapest", "fastest", "most_comfortable", "safest"}
    for w in [*SLIDER_PRESETS.values(), NIGHT_WEIGHTS]:
        assert Weights(**w).total() == pytest.approx(1.0)
    assert SLIDER_PRESETS["cheapest"]["cost"] == 0.40  # Frontend Guide §7


# ---------------------------------------------------------------- geocoder
NOMINATIM_ROWS = [
    {"lat": "18.5293", "lon": "73.8568", "name": "College of Engineering Pune", "type": "university"},
    {"lat": "18.5293", "lon": "73.8568", "name": "COEP duplicate", "type": "university"},
    {"lat": "28.61", "lon": "77.20", "name": "Delhi Gate", "type": "attraction"},
    {
        "lat": "18.5018",
        "lon": "73.8636",
        "display_name": "Swargate, Pune, Maharashtra",
        "type": "bus_station",
    },
    {"lat": "bad", "lon": "73.8"},
]


def test_geocoder_parse_filters_and_maps_kinds() -> None:
    out = geocoder.parse_results(NOMINATIM_ROWS)
    assert [o["name"] for o in out] == ["College of Engineering Pune", "Swargate"]
    assert [o["kind"] for o in out] == ["college", "station"]
    assert {o["city"] for o in out} == {"pune"}


class MemCache:
    """Just enough of app.data.cache.Cache for the geocoder."""

    def __init__(self) -> None:
        self.store: dict[str, object] = {}
        self.locks: set[str] = set()

    async def get_geocode(self, q: str) -> object | None:
        return self.store.get(q)

    async def set_geocode(self, q: str, v: object) -> bool:
        self.store[q] = v
        return True

    async def try_lock(self, key: str, ttl_ms: int) -> bool | None:
        if key in self.locks:
            return False
        self.locks.add(key)
        return True


@respx.mock
async def test_geocoder_policy_cache_and_throttle(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "GEOCODER_ENABLED", True)
    route = respx.get(get_settings().GEOCODER_URL.rstrip("/") + "/search").mock(
        return_value=httpx.Response(200, json=NOMINATIM_ROWS)
    )
    cache = MemCache()
    first = await geocoder.search("College of Engineering", lang="en", cache=cache)  # type: ignore[arg-type]
    assert [r["name"] for r in first] == ["College of Engineering Pune", "Swargate"]
    req = route.calls.last.request
    assert req.headers["User-Agent"] == get_settings().GEOCODER_USER_AGENT
    assert req.url.params["bounded"] == "1" and req.url.params["countrycodes"] == "in"
    # cached: no second HTTP call, even though the 1 req/s lock is still held
    again = await geocoder.search("college of  engineering", lang="en", cache=cache)  # type: ignore[arg-type]
    assert again == first and route.call_count == 1
    # a new query inside the same second is skipped, not queued
    assert await geocoder.search("Shaniwar Wada", lang="en", cache=cache) == []  # type: ignore[arg-type]
    assert route.call_count == 1
    # short queries never go out
    assert await geocoder.search("co", lang="en", cache=MemCache()) == []  # type: ignore[arg-type]
    assert route.call_count == 1


@respx.mock
async def test_geocoder_errors_give_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "GEOCODER_ENABLED", True)
    respx.get(get_settings().GEOCODER_URL.rstrip("/") + "/search").mock(return_value=httpx.Response(503))
    assert await geocoder.search("Shaniwar Wada", lang="en", cache=MemCache()) == []  # type: ignore[arg-type]


async def test_geocoder_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "GEOCODER_ENABLED", False)
    assert await geocoder.search("Shaniwar Wada", lang="en", cache=MemCache()) == []  # type: ignore[arg-type]


# ---------------------------------------------------------------- export_feedback CSV
def test_export_feedback_csv(tmp_path: Path) -> None:
    from scripts import export_feedback as ef

    rows = [
        {
            "city": "pune",
            "route_id": "PUN:125",
            "stop_id": "PUN:S_2231",
            "time": datetime(2026, 11, 10, 2, 40, tzinfo=UTC),
            "crowd": "Standing",
            "could_board": True,
        }
    ]
    path = ef.out_path(date(2026, 11, 10), tmp_path)
    assert path.name == "crowd_feedback_2026-11-10.csv"
    assert ef.write_csv(rows, path) == 1
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "city,route_id,stop_id,time,crowd,could_board"
    assert lines[1] == "pune,PUN:125,PUN:S_2231,2026-11-10T08:10:00+05:30,Standing,true"
    start, end = ef.day_window(date(2026, 11, 10))
    assert start.isoformat() == "2026-11-10T00:00:00+05:30" and end - start == timedelta(days=1)


def test_export_feedback_has_no_user_column() -> None:
    from scripts import export_feedback as ef

    assert "user" not in " ".join(ef.COLUMNS) and "user" not in ef.SQL.split("FROM")[0]
