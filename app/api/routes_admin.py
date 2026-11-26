"""(+) GET /health, GET /v1/models/status, POST /internal/live-events (Backend Guide §6).

/v1/models/status is built in Phase 2; /internal/live-events in Phase 13.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(tags=["admin"])


@router.get("/health")
async def health() -> dict[str, object]:
    s = get_settings()
    return {"status": "ok", "env": s.APP_ENV, "demo_mode": s.DEMO_MODE}
