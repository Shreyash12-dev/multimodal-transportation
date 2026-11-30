"""(+) Health probes for GET /health and the voice_enabled flag of GET /v1/config.

Every probe has a short timeout and never raises: the result is {ok, latency_ms, error?}. The language-service
answer is cached for a few seconds so /v1/config (called at every app start) does not hit it each time.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any, Final

import httpx

from app.core.config import get_settings

LANG_CACHE_S: Final = 30.0

_lang_cache: tuple[float, bool] | None = None
_probe: asyncio.Task[bool] | None = None


async def timed(check: Callable[[], Awaitable[Any]], timeout_ms: int) -> dict[str, Any]:
    """Run one check: ok when it returns a truthy value within timeout_ms."""
    start = time.perf_counter()
    try:
        ok = bool(await asyncio.wait_for(check(), timeout=timeout_ms / 1000))
        error = None if ok else "check returned false"
    except TimeoutError:
        ok, error = False, f"timeout after {timeout_ms} ms"
    except Exception as exc:
        ok, error = False, f"{type(exc).__name__}: {exc}"[:200]
    out: dict[str, Any] = {"ok": ok, "latency_ms": int((time.perf_counter() - start) * 1000)}
    if error:
        out["error"] = error
    return out


async def http_ok(url: str, timeout_ms: int | None = None) -> bool:
    """GET url; true on any 2xx."""
    t = (timeout_ms or get_settings().HEALTH_TIMEOUT_MS) / 1000
    async with httpx.AsyncClient(timeout=t) as client:
        r = await client.get(url)
    return r.is_success


async def _probe_lang() -> bool:
    global _lang_cache
    try:
        up = await http_ok(get_settings().lang_service_health_url)
    except Exception:
        up = False
    _lang_cache = (time.monotonic(), up)
    return up


async def lang_service_up(*, use_cache: bool = True) -> bool:
    """Language service /health answers 2xx (drives voice_enabled). An empty ASR_URL means voice is not
    deployed: nothing is asked.

    Callers share one probe at a time. Looking up the name of a service that is not running takes seconds
    and holds one of the loop's few resolver threads; many probes at once would leave none for Redis and the
    database, whose connections then time out."""
    global _probe
    if not get_settings().ASR_URL:
        return False
    now = time.monotonic()
    if use_cache and _lang_cache is not None and now - _lang_cache[0] < LANG_CACHE_S:
        return _lang_cache[1]
    if _probe is None or _probe.done() or _probe.get_loop() is not asyncio.get_running_loop():
        _probe = asyncio.create_task(_probe_lang())
    return await asyncio.shield(_probe)  # a caller that gives up does not stop the others' probe


def reset_cache() -> None:
    global _lang_cache, _probe
    _lang_cache = None
    _probe = None
