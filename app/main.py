"""FastAPI entry point.

Startup warms, in the background, what the first request would otherwise pay for (Backend Guide §12): OTP
(retried until it answers, since it takes longer to start than the API), the database connection and holiday
calendar, and the in-memory place index. Security headers, body limits, CORS and request logs: app/api/
middleware.py and docs/SECURITY.md.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from typing import Any, Final

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agents.conversation.geocode import memory_entries
from app.api import (
    routes_admin,
    routes_alerts,
    routes_auth,
    routes_booking,
    routes_chat,
    routes_feedback,
    routes_places,
    routes_user,
    routes_voice,
)
from app.api.middleware import (
    REQUEST_ID_HEADER,
    BodyLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
    body_limit,
)
from app.clients.http_pool import close_shared_clients
from app.clients.llm_client import close_llm_client
from app.clients.model_client import close_model_client
from app.clients.routing_client import close_routing_client, get_routing_client
from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.logging import setup_logging
from app.data.reference import get_reference_data

OTP_WARMUP_ATTEMPTS: Final = 30
OTP_WARMUP_PAUSE_S: Final = 5.0


async def warm_up_otp() -> bool:
    """Until every city answers (OTP needs a minute or two after a start), then give up quietly."""
    for attempt in range(OTP_WARMUP_ATTEMPTS):
        if await get_routing_client().warm_up():
            return True
        if attempt + 1 < OTP_WARMUP_ATTEMPTS:
            await asyncio.sleep(OTP_WARMUP_PAUSE_S)
    return False


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Startup: warm up in the background. Shutdown: close the keep-alive clients."""
    warm: list[asyncio.Task[Any]] = []
    if get_settings().OTP_WARMUP:
        warm.append(asyncio.create_task(warm_up_otp()))
    if get_settings().REFERENCE_WARMUP:
        warm.append(asyncio.create_task(get_reference_data().warm_up()))
        warm.append(asyncio.create_task(asyncio.to_thread(memory_entries)))
    try:
        yield
    finally:
        for task in warm:
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        await close_routing_client()
        await close_model_client()
        await close_llm_client()
        await close_shared_clients()


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.LOG_LEVEL)
    public = settings.APP_ENV in ("staging", "prod")

    app = FastAPI(
        title="AI Multimodal Travel Decision Agent",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if public else "/docs",
        redoc_url=None if public else "/redoc",
        openapi_url=None if public else "/openapi.json",
    )
    # added inside out: the last one added runs first
    app.add_middleware(BodyLimitMiddleware, limit_for=body_limit(settings))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=False,  # the app sends a Bearer token, never cookies
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER, "Retry-After"],
        max_age=600,
    )
    app.add_middleware(SecurityHeadersMiddleware, https=public)
    app.add_middleware(RequestContextMiddleware)

    install_error_handlers(app)
    for module in (
        routes_admin,
        routes_auth,
        routes_user,
        routes_places,
        routes_voice,
        routes_feedback,
        routes_chat,
        routes_booking,
        routes_alerts,
    ):
        app.include_router(module.router)
    return app


app = create_app()
