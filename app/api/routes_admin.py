"""(+) GET /health, GET /v1/models/status, GET /metrics, POST /internal/live-events (Backend Guide §6).

/health probes db, redis, otp, ml and lang in parallel (HEALTH_TIMEOUT_MS each) and always answers 200 with
status ok (db, redis and otp up) or degraded. ml and lang are optional: the stubs and template text cover them
(CLAUDE.md rule 4), so they show in checks but do not degrade the status. otp is checked per city (checks.otp.
cities): the router that serves the city must have its bus feed loaded; otp is ok only when every city is.

/v1/models/status: the registry (from ml-serving /registry, else the local registry.json), the USE_STUB flags,
the rules versions, and per model the recent calls, stub rate, error rate and latency (average, p50, p95) from
model_call_log. In staging and prod the internal ml-serving address is left out, as are /health's error texts.

/metrics: Prometheus text format (app/core/metrics.py). Open in dev and test; elsewhere it needs the service
token (Authorization: Bearer), and the public proxy does not forward it at all.

/internal/live-events (service token only): delay events from the worker or an operator feed become alerts on
the active bookings of that route (Agent 9), pushed through FCM.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from functools import partial
from pathlib import Path
from typing import Annotated, Any, Final, get_args

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.monitoring import agent as monitoring
from app.api.deps import CacheDep, SessionDep, bearer, require_service_token
from app.api.routes_alerts import PushDep
from app.clients.routing_client import RoutingClient
from app.clients.service_health import http_ok, lang_service_up, timed
from app.core import metrics
from app.core.config import get_settings
from app.core.logging import get_logger
from app.data import db
from app.schemas.agents import MonitoringInput
from app.schemas.common import ModelName
from app.stubs import RULES_VERSIONS
from app.utils.cities import CITIES
from app.utils.time import now_ist

router = APIRouter(tags=["admin"])
log = get_logger(__name__)

REQUIRED_CHECKS: Final = ("db", "redis", "otp")
LOCAL_REGISTRY: Final = (
    Path(__file__).resolve().parents[2] / "ml" / "TravelAI" / "03_models" / "registry.json"
)
MODELS: Final[tuple[str, ...]] = get_args(ModelName)


def _public() -> bool:
    return get_settings().APP_ENV in ("staging", "prod")


async def _db_ok() -> bool:
    async with db.get_engine().connect() as conn:
        return (await conn.execute(text("SELECT 1"))).scalar_one() == 1


async def _city_loaded(otp: RoutingClient, city: str, timeout_ms: int) -> bool:
    feed = CITIES[city].bus_feed
    if feed not in await otp.feeds(city, timeout_s=timeout_ms / 1000):
        raise LookupError(f"feed {feed} not loaded")
    return True


async def _otp_check(timeout_ms: int) -> dict[str, Any]:
    """One check per city against the router that serves it."""
    otp = RoutingClient(timeout_ms=timeout_ms)
    try:
        results = await asyncio.gather(
            *(timed(partial(_city_loaded, otp, city, timeout_ms), timeout_ms) for city in CITIES)
        )
    finally:
        await otp.aclose()
    by_city = dict(zip(CITIES, results, strict=True))
    failed = [f"{city}: {r.get('error')}" for city, r in by_city.items() if not r["ok"]]
    out: dict[str, Any] = {
        "ok": not failed,
        "latency_ms": max(r["latency_ms"] for r in results),
        "cities": by_city,
    }
    if failed:
        out["error"] = "; ".join(failed)[:200]
    return out


@router.get("/health")
async def health(cache: CacheDep) -> dict[str, Any]:
    s = get_settings()
    t = s.HEALTH_TIMEOUT_MS
    names = ("db", "redis", "otp", "ml", "lang")
    results = await asyncio.gather(
        timed(_db_ok, t),
        timed(cache.ping, t),
        _otp_check(t),
        timed(lambda: http_ok(s.MODEL_BASE_URL.rstrip("/") + "/health", t), t),
        timed(lambda: lang_service_up(use_cache=False), t),
    )
    checks = dict(zip(names, results, strict=True))
    status = "ok" if all(checks[n]["ok"] for n in REQUIRED_CHECKS) else "degraded"
    if _public():
        checks = _without_errors(checks)
    return {"status": status, "env": s.APP_ENV, "demo_mode": s.DEMO_MODE, "checks": checks}


def _without_errors(checks: dict[str, Any]) -> dict[str, Any]:
    """Error texts name internal hosts: they stay in the logs on a public server."""
    return {
        name: {k: _without_errors(v) if k == "cities" else v for k, v in check.items() if k != "error"}
        for name, check in checks.items()
    }


async def _registry() -> tuple[dict[str, Any] | None, str | None]:
    """(models -> registry entry, source)."""
    s = get_settings()
    try:
        async with httpx.AsyncClient(timeout=s.HEALTH_TIMEOUT_MS / 1000) as client:
            r = await client.get(s.MODEL_BASE_URL.rstrip("/") + "/registry")
        r.raise_for_status()
        models = r.json().get("models")
        if isinstance(models, dict):
            return models, "ml-serving"
    except (httpx.HTTPError, ValueError):
        pass
    try:
        return json.loads(LOCAL_REGISTRY.read_text(encoding="utf-8")), "file"
    except (OSError, ValueError):
        return None, None


_RECENT_SQL = text(
    """
    SELECT model,
           count(*) AS calls,
           count(*) FILTER (WHERE used_stub) AS stub_calls,
           count(*) FILTER (WHERE error IS NOT NULL) AS errors,
           avg(latency_ms) AS avg_latency_ms,
           percentile_disc(0.5) WITHIN GROUP (ORDER BY latency_ms) AS p50_latency_ms,
           percentile_disc(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_latency_ms,
           (array_agg(model_version ORDER BY created_at DESC))[1] AS last_version,
           max(created_at) AS last_call
    FROM model_call_log
    WHERE created_at > now() - make_interval(mins => :window)
    GROUP BY model
    """
)


async def _recent(
    session: AsyncSession, window_min: int
) -> tuple[dict[str, dict[str, Any]] | None, str | None]:
    try:
        rows = (await session.execute(_RECENT_SQL, {"window": window_min})).mappings().all()
    except Exception as exc:
        with contextlib.suppress(Exception):
            await session.rollback()
        return None, f"{type(exc).__name__}"
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        calls = int(r["calls"])
        out[r["model"]] = {
            "calls": calls,
            "stub_calls": int(r["stub_calls"]),
            "stub_rate": round(int(r["stub_calls"]) / calls, 4) if calls else None,
            "errors": int(r["errors"]),
            "error_rate": round(int(r["errors"]) / calls, 4) if calls else None,
            "avg_latency_ms": round(float(r["avg_latency_ms"]), 1)
            if r["avg_latency_ms"] is not None
            else None,
            "p50_latency_ms": r["p50_latency_ms"],
            "p95_latency_ms": r["p95_latency_ms"],
            "last_version": r["last_version"],
            "last_call": r["last_call"].isoformat() if r["last_call"] else None,
        }
    return out, None


@router.get("/v1/models/status")
async def models_status(
    session: SessionDep, window_min: Annotated[int, Query(ge=1, le=7 * 24 * 60)] = 60
) -> dict[str, Any]:
    s = get_settings()
    (registry, source), (recent, recent_error) = await asyncio.gather(
        _registry(), _recent(session, window_min)
    )
    models: dict[str, Any] = {}
    for m in MODELS:
        stats = (recent or {}).get(m)
        models[m] = {
            "use_stub": s.use_stub(m),  # type: ignore[arg-type]
            "rules_version": RULES_VERSIONS[m],
            "registry": (registry or {}).get(m),
            "recent": stats or {"calls": 0, "stub_calls": 0, "stub_rate": None, "error_rate": None},
        }
    out: dict[str, Any] = {
        "model_base_url": None if _public() else s.MODEL_BASE_URL,
        "registry_source": source,
        "window_min": window_min,
        "models": models,
    }
    if recent_error:
        out["recent_error"] = recent_error
    return out


async def require_metrics_access(
    x_service_token: Annotated[str | None, Header()] = None,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)] = None,
) -> None:
    if _public():
        await require_service_token(x_service_token, creds)


@router.get("/metrics", include_in_schema=False, dependencies=[Depends(require_metrics_access)])
async def prometheus_metrics() -> Response:
    body, content_type = metrics.render()
    return Response(body, media_type=content_type)


@router.post("/internal/live-events", dependencies=[Depends(require_service_token)], status_code=202)
async def live_events(
    body: MonitoringInput, session: SessionDep, push: PushDep, background: BackgroundTasks
) -> JSONResponse:
    """{booking_id?, live_events: [{type, route_id, delay_min}], feedback?} -> alerts for the active bookings
    on
    those routes (Agent 9), committed, then pushed through FCM after the response."""
    result = await monitoring.run(body, session, now_ist())
    await session.commit()  # alerts are stored before any push goes out
    if result.notifications:
        background.add_task(monitoring.deliver, result.notifications, push)
    log.info(
        "live_events_handled",
        extra={"count": len(body.live_events), "alerts": len(result.output.alerts)},
    )
    return JSONResponse(
        {
            "accepted": len(body.live_events),
            "handled": True,
            "alerts": len(result.output.alerts),
            "feedback_saved": result.output.feedback_saved,
        },
        status_code=202,
    )
