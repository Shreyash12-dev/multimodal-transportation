"""Shared FastAPI dependencies: auth, rate limit, service token (Backend Guide §6, §13).

- get_current_user: Authorization: Bearer <access JWT>. The user id always comes from the token, never from
  a body. The user row must still exist, so a token issued before Delete my data stops working at once.
- plan_rate_limit: 30 plan calls per minute per user, counted in Redis under rate:{user_id}:{minute}.
  Redis down -> fail open (the cache returns 0), a cache outage never blocks planning.
- user_limit(scope, setting): the same per-minute count for other calls that cost money or disk, or feed the
  training data. address_limit(scope, setting): per client address and 15 minutes, for the login calls (the
  address is stored only as a keyed hash). Both fail open too; OTP codes keep their own attempt limits.
- require_service_token: /internal/* endpoints for the worker or an operator feed (SERVICE_TOKEN).
"""

from __future__ import annotations

import hmac
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated, Final

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import Forbidden, RateLimited, Unauthorized
from app.core.security import InvalidToken, decode_token, hash_address
from app.data import db
from app.data.cache import Cache, get_cache

bearer = HTTPBearer(auto_error=False)
_WWW_AUTH = {"WWW-Authenticate": "Bearer"}


def cache_dep() -> Cache:
    """Overridable in tests (one Cache per event loop)."""
    return get_cache()


SessionDep = Annotated[AsyncSession, Depends(db.get_session)]
CacheDep = Annotated[Cache, Depends(cache_dep)]


@dataclass(frozen=True)
class CurrentUser:
    id: str
    token_jti: str


async def get_current_user(
    session: SessionDep,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> CurrentUser:
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise Unauthorized("Missing bearer token", headers=_WWW_AUTH)
    try:
        claims = decode_token(creds.credentials, "access")
    except InvalidToken as exc:
        msg = "Token expired" if "expired" in str(exc).lower() else "Invalid token"
        raise Unauthorized(msg, headers=_WWW_AUTH) from exc
    exists = (await session.execute(select(db.User.id).where(db.User.id == claims.sub))).scalar_one_or_none()
    if exists is None:
        raise Unauthorized("Account no longer exists", headers=_WWW_AUTH)
    return CurrentUser(id=claims.sub, token_jti=claims.jti)


UserDep = Annotated[CurrentUser, Depends(get_current_user)]


async def plan_rate_limit(user: UserDep, cache: CacheDep) -> None:
    """Attach to POST /v1/plan (and other plan-like calls): 429 after PLAN_RATE_LIMIT_PER_MIN in a minute."""
    limit = get_settings().PLAN_RATE_LIMIT_PER_MIN
    count = await cache.incr_rate(user.id)
    if count > limit:
        retry_after = 60 - int(time.time()) % 60
        raise RateLimited(
            f"More than {limit} plan requests in a minute. Please wait a moment.",
            headers={"Retry-After": str(max(1, retry_after))},
        )


ADDRESS_WINDOW_S: Final = 15 * 60


def user_limit(scope: str, setting: str) -> Callable[..., Awaitable[None]]:
    """429 after `setting` calls of one user in a minute."""

    async def check(user: UserDep, cache: CacheDep) -> None:
        limit = int(getattr(get_settings(), setting))
        if await cache.incr_rate(f"{scope}:{user.id}") > limit:
            retry_after = 60 - int(time.time()) % 60
            raise RateLimited(
                "Too many requests. Please wait a moment.",
                headers={"Retry-After": str(max(1, retry_after))},
            )

    return check


def address_limit(scope: str, setting: str) -> Callable[..., Awaitable[None]]:
    """429 after `setting` calls from one client address in 15 minutes. Behind a proxy the address comes
    from its X-Forwarded-For (uvicorn --proxy-headers, deploy/docker-compose.prod.yml)."""

    async def check(request: Request, cache: CacheDep) -> None:
        if request.client is None:
            return
        limit = int(getattr(get_settings(), setting))
        key = f"rate_addr:{scope}:{hash_address(request.client.host)}"
        if await cache.incr_window(key, ADDRESS_WINDOW_S) > limit:
            raise RateLimited(
                "Too many requests from this network. Please try again later.",
                headers={"Retry-After": str(ADDRESS_WINDOW_S)},
            )

    return check


async def require_service_token(
    x_service_token: Annotated[str | None, Header()] = None,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)] = None,
) -> None:
    """X-Service-Token: <SERVICE_TOKEN> (or Authorization: Bearer <SERVICE_TOKEN>)."""
    presented = x_service_token or (creds.credentials if creds else None)
    if not presented:
        raise Unauthorized("Service token required")
    if not hmac.compare_digest(presented.encode(), get_settings().SERVICE_TOKEN.encode()):
        raise Forbidden("Invalid service token")
