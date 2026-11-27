"""arq worker entry point: `arq worker.main.WorkerSettings`.

Jobs so far: heartbeat, and the hourly voice-media purge (files older than 24 h, CLAUDE.md rule 10).
Pollers, monitoring events, nightly feedback export and cache warm-up are added in later phases.
"""

from __future__ import annotations

import asyncio
from typing import Any, ClassVar

from arq import cron
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.data.media import purge_voice_media


async def heartbeat(ctx: dict[str, Any]) -> str:
    return "ok"


async def purge_voice_media_job(ctx: dict[str, Any]) -> int:
    """Delete uploaded voice audio older than MEDIA_URL_TTL_S (24 h)."""
    return await asyncio.to_thread(purge_voice_media)


class WorkerSettings:
    functions: ClassVar[list[Any]] = [heartbeat, purge_voice_media_job]
    cron_jobs: ClassVar[list[Any]] = [cron(purge_voice_media_job, minute={7}, run_at_startup=True)]
    redis_settings = RedisSettings.from_dsn(get_settings().REDIS_URL)
