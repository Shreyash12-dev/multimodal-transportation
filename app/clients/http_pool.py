"""Keep-alive HTTP clients shared by the outside-service calls (Backend Guide §12 speed tips).

    shared_client("weather", verify=tls_context()) -> the same httpx.AsyncClient on every call

One client per name and event loop: a TCP / TLS connection is opened once and reused, instead of once per
request (a cold TLS connection takes 1-3 s). An AsyncClient is bound to the loop that first used it, so tests
and scripts that start their own loop get their own client. Callers pass the timeout on each request.
close_shared_clients() runs at API and worker shutdown. OTP (routing_client), ml-serving (model_client), the
LLM and FCM keep their own long-lived clients.
"""

from __future__ import annotations

import asyncio
import weakref
from typing import Any, Final

import httpx

LIMITS: Final = httpx.Limits(max_connections=20, max_keepalive_connections=10, keepalive_expiry=60)

_pools: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, httpx.AsyncClient]] = (
    weakref.WeakKeyDictionary()
)


def shared_client(name: str, **options: Any) -> httpx.AsyncClient:
    """The running loop's client called `name`; `options` apply when it is first created."""
    pool = _pools.setdefault(asyncio.get_running_loop(), {})
    client = pool.get(name)
    if client is None or client.is_closed:
        client = pool[name] = httpx.AsyncClient(limits=LIMITS, **options)
    return client


async def close_shared_clients() -> None:
    """Close the running loop's clients."""
    for client in _pools.pop(asyncio.get_running_loop(), {}).values():
        await client.aclose()
