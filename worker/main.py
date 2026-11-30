"""arq worker entry point: `arq worker.main.WorkerSettings` (compose service `worker`).

Schedule (IST: WorkerSettings.timezone, whatever the container's clock zone is):
    warm_weather_job        hourly at :00 (and at startup)
    weather_archive_job     00:20
    traffic_poll_job        :00 :15 :30 :45
    live_bus_poll_job       every minute
    monitoring_sweep_job    every 2 minutes
    retention_job           03:00
    nightly_export_job      02:10
    cache_warmup_job        04:30
    purge_voice_media_job   hourly at :07 (and at startup)
Job details: worker/jobs.py.
"""

from __future__ import annotations

import logging
from typing import Any, ClassVar

import httpx
from arq import cron
from arq.connections import RedisSettings

from app.clients.http_pool import close_shared_clients
from app.clients.model_client import close_model_client
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.utils.time import IST
from worker.jobs import (
    cache_warmup_job,
    live_bus_poll_job,
    monitoring_sweep_job,
    nightly_export_job,
    purge_voice_media_job,
    retention_job,
    traffic_poll_job,
    warm_weather_job,
    weather_archive_job,
)


async def heartbeat(ctx: dict[str, Any]) -> str:
    return "ok"


async def startup(ctx: dict[str, Any]) -> None:
    setup_logging(get_settings().LOG_LEVEL)
    logging.getLogger("arq").propagate = False  # arq prints its own job lines; do not print them twice
    ctx["http"] = httpx.AsyncClient(timeout=10)


async def shutdown(ctx: dict[str, Any]) -> None:
    http = ctx.pop("http", None)
    if http is not None:
        await http.aclose()
    await close_model_client()
    await close_shared_clients()


JOBS: list[Any] = [
    heartbeat,
    warm_weather_job,
    weather_archive_job,
    traffic_poll_job,
    live_bus_poll_job,
    monitoring_sweep_job,
    nightly_export_job,
    cache_warmup_job,
    retention_job,
    purge_voice_media_job,
]


class WorkerSettings:
    functions: ClassVar[list[Any]] = JOBS
    cron_jobs: ClassVar[list[Any]] = [
        cron(warm_weather_job, minute={0}, run_at_startup=True),
        cron(weather_archive_job, hour={0}, minute={20}),
        cron(traffic_poll_job, minute={0, 15, 30, 45}),
        cron(live_bus_poll_job, second={0}),
        cron(monitoring_sweep_job, minute=set(range(0, 60, 2))),
        cron(nightly_export_job, hour={2}, minute={10}),
        cron(retention_job, hour={3}, minute={0}),
        cron(cache_warmup_job, hour={4}, minute={30}),
        cron(purge_voice_media_job, minute={7}, run_at_startup=True),
    ]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().REDIS_URL)
    timezone = IST  # cron times above are Indian Standard Time
