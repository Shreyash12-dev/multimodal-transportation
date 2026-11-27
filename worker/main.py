"""arq worker entry point: `arq worker.main.WorkerSettings`.

Jobs so far: heartbeat, the hourly voice-media purge (files older than 24 h, CLAUDE.md rule 10) and the
weather cache warm-up every 30 minutes (today and tomorrow per city; plan requests read it from Redis).
Pollers, monitoring events and the nightly feedback export schedule are added in later phases.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any, ClassVar

from arq import cron
from arq.connections import RedisSettings

from app.clients.weather_client import warm_weather
from app.core.config import get_settings
from app.data.cache import get_cache
from app.data.media import purge_voice_media
from app.utils.geo import CITY_CENTER
from app.utils.time import now_ist


async def heartbeat(ctx: dict[str, Any]) -> str:
    return "ok"


async def purge_voice_media_job(ctx: dict[str, Any]) -> int:
    """Delete uploaded voice audio older than MEDIA_URL_TTL_S (24 h)."""
    return await asyncio.to_thread(purge_voice_media)


async def warm_weather_job(ctx: dict[str, Any]) -> int:
    """Refresh weather:{city}:{hour} for today and tomorrow (Open-Meteo, one call per city-day)."""
    today = now_ist().date()
    return await warm_weather(tuple(CITY_CENTER), (today, today + timedelta(days=1)), get_cache())


class WorkerSettings:
    functions: ClassVar[list[Any]] = [heartbeat, purge_voice_media_job, warm_weather_job]
    cron_jobs: ClassVar[list[Any]] = [
        cron(purge_voice_media_job, minute={7}, run_at_startup=True),
        cron(warm_weather_job, minute={0, 30}, run_at_startup=True),
    ]
    redis_settings = RedisSettings.from_dsn(get_settings().REDIS_URL)
