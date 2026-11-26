"""arq worker entry point: `arq worker.main.WorkerSettings`.

Jobs (pollers, monitoring events, nightly feedback export, cache warm-up) are added in Phase 13.
"""

from __future__ import annotations

from typing import Any, ClassVar

from arq.connections import RedisSettings

from app.core.config import get_settings


async def heartbeat(ctx: dict[str, Any]) -> str:
    return "ok"


class WorkerSettings:
    functions: ClassVar[list[Any]] = [heartbeat]
    redis_settings = RedisSettings.from_dsn(get_settings().REDIS_URL)
