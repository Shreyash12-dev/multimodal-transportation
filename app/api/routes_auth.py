"""(+) POST /v1/auth/otp/request, /v1/auth/otp/verify, /v1/auth/refresh (Backend Guide §6, §13; Frontend S03).

- request: the OTP is kept only as a keyed hash in Redis (otp:{phone_hash}, 5 min). DEMO_MODE uses
  DEMO_OTP and answers demo=true (the app shows "Demo login"); otherwise the code goes out by SMS. Sends
  are limited per number (OTP_REQUESTS_PER_15_MIN).
- verify: every attempt is counted before the code is compared, so a burst of parallel guesses gets no more
  tries than one at a time (OTP_MAX_ATTEMPTS, then the OTP is discarded). On success the user is
  created with phone_hash only, and an access token (15 min) and a refresh token (REFRESH_TOKEN_DAYS) are
  returned. If Redis is down in DEMO_MODE, DEMO_OTP is accepted so the demo still works; otherwise 503.
- refresh: rotates the refresh token (the old one is revoked; presenting a revoked one revokes them all).
- logout: revokes the refresh token that is sent, so a copy of it stops working.
New users and tokens are committed before the answer: the app uses them at once.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import CacheDep, SessionDep, address_limit
from app.clients.sms_client import send_otp
from app.core.config import get_settings
from app.core.errors import RateLimited, ServiceUnavailable, Unauthorized, ValidationFailed
from app.core.logging import get_logger
from app.core.security import (
    InvalidToken,
    create_token,
    decode_token,
    generate_otp,
    hash_otp,
    hash_phone,
    normalise_phone,
    otp_matches,
)
from app.data import users
from app.data.cache import OTP_SEND_WINDOW_S, otp_fail_key, otp_key, otp_send_key
from app.schemas.response import OtpRequest, OtpRequestResponse, OtpVerify, RefreshRequest, TokenResponse

router = APIRouter(prefix="/v1/auth", tags=["auth"])
log = get_logger(__name__)

SENDS = [Depends(address_limit("otp_request", "OTP_REQUEST_IP_LIMIT_15_MIN"))]
CHECKS = [Depends(address_limit("auth", "AUTH_IP_LIMIT_15_MIN"))]


def _phone(raw: str) -> tuple[str, str]:
    """(normalised digits, phone_hash); 422 for something that is not a phone number."""
    try:
        digits = normalise_phone(raw)
    except ValueError as exc:
        raise ValidationFailed("phone: not a valid phone number") from exc
    return digits, hash_phone(digits)


async def _issue_tokens(session: SessionDep, user_id: str, *, is_new: bool | None) -> TokenResponse:
    s = get_settings()
    access, access_claims = create_token(user_id, "access")
    refresh, refresh_claims = create_token(user_id, "refresh")
    await users.store_refresh_token(session, user_id, refresh_claims.jti, refresh_claims.exp)
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in_s=access_claims.exp - access_claims.iat,
        user_id=user_id,
        is_new_user=is_new,
        demo=s.DEMO_MODE,
    )


@router.post("/otp/request", response_model=OtpRequestResponse, dependencies=SENDS)
async def otp_request(body: OtpRequest, cache: CacheDep) -> OtpRequestResponse:
    s = get_settings()
    digits, phone_hash = _phone(body.phone)
    sends = await cache.incr_window(otp_send_key(phone_hash), OTP_SEND_WINDOW_S)
    if sends > s.OTP_REQUESTS_PER_15_MIN:
        raise RateLimited(
            "Too many codes requested. Try again in 15 minutes.", headers={"Retry-After": "900"}
        )

    code = s.DEMO_OTP if s.DEMO_MODE else generate_otp()
    stored = await cache.set_json(otp_key(phone_hash), {"h": hash_otp(phone_hash, code)}, s.OTP_TTL_S)
    await cache.delete(otp_fail_key(phone_hash))
    if not stored and not s.DEMO_MODE:
        raise ServiceUnavailable("Login is temporarily unavailable. Please try again.")
    if not s.DEMO_MODE:
        await send_otp(digits, code)
    return OtpRequestResponse(sent=True, expires_in_s=s.OTP_TTL_S, demo=s.DEMO_MODE)


@router.post("/otp/verify", response_model=TokenResponse, dependencies=CHECKS)
async def otp_verify(body: OtpVerify, session: SessionDep, cache: CacheDep) -> TokenResponse:
    s = get_settings()
    _, phone_hash = _phone(body.phone)
    record = await cache.get_json(otp_key(phone_hash))

    if record is None:
        if s.DEMO_MODE and not cache.available and body.otp == s.DEMO_OTP:
            log.warning("otp_verify_without_redis_demo")
        elif not cache.available:
            raise ServiceUnavailable("Login is temporarily unavailable. Please try again.")
        else:
            raise Unauthorized("Code expired or not requested. Request a new code.")
    else:
        attempt = await cache.incr_window(otp_fail_key(phone_hash), s.OTP_TTL_S)
        right = attempt <= s.OTP_MAX_ATTEMPTS and otp_matches(phone_hash, body.otp, str(record.get("h", "")))
        if not right:
            if attempt >= s.OTP_MAX_ATTEMPTS:
                await cache.delete(otp_key(phone_hash))
                raise RateLimited("Too many wrong codes. Request a new code.")
            raise Unauthorized("Wrong code")

    await cache.delete(otp_key(phone_hash), otp_fail_key(phone_hash))
    user_id, created = await users.get_or_create_user(session, phone_hash, body.language)
    tokens = await _issue_tokens(session, user_id, is_new=created)
    await session.commit()  # before the answer: the next request must find the user (it did not always)
    return tokens


@router.post("/refresh", response_model=TokenResponse, dependencies=CHECKS)
async def refresh(body: RefreshRequest, session: SessionDep) -> TokenResponse:
    try:
        claims = decode_token(body.refresh_token, "refresh")
    except InvalidToken as exc:
        raise Unauthorized("Invalid or expired refresh token") from exc
    outcome = await users.consume_refresh_token(session, claims.sub, claims.jti)
    if outcome == "reused":
        # commit the revocation even though this request fails
        await session.commit()
        raise Unauthorized("Refresh token already used. Please log in again.")
    if outcome != "ok":
        raise Unauthorized("Invalid or expired refresh token")
    tokens = await _issue_tokens(session, claims.sub, is_new=None)
    await session.commit()
    return tokens


@router.post("/logout", dependencies=CHECKS)
async def logout(body: RefreshRequest, session: SessionDep) -> dict[str, bool]:
    """Revoke this refresh token. Always answers the same: it tells nothing about a token that is not
    valid."""
    try:
        claims = decode_token(body.refresh_token, "refresh")
    except InvalidToken:
        return {"logged_out": True}
    await users.revoke_refresh_token(session, claims.sub, claims.jti)
    await session.commit()
    return {"logged_out": True}
