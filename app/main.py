"""FastAPI entry point."""

from __future__ import annotations

import asyncio
import contextlib
import secrets
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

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
from app.clients.llm_client import close_llm_client
from app.clients.model_client import close_model_client
from app.clients.routing_client import close_routing_client, get_routing_client
from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.logging import request_id_var, setup_logging
from app.data.reference import get_reference_data

REQUEST_ID_HEADER = "X-Request-ID"


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Startup: warm OTP and the reference-data DB connection in the background (Backend Guide §12).
    Shutdown: close the keep-alive clients."""
    warm: list[asyncio.Task[bool]] = []
    if get_settings().OTP_WARMUP:
        warm.append(asyncio.create_task(get_routing_client().warm_up()))
    if get_settings().REFERENCE_WARMUP:
        warm.append(asyncio.create_task(get_reference_data().warm_up()))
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


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.LOG_LEVEL)

    app = FastAPI(
        title="AI Multimodal Travel Decision Agent",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],
    )

    @app.middleware("http")
    async def request_id_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        rid = request.headers.get(REQUEST_ID_HEADER) or f"r_{secrets.token_hex(4)}"
        token = request_id_var.set(rid)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers[REQUEST_ID_HEADER] = rid
        return response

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
