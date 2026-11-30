"""Security helpers: phone hashing, JWTs, OTP hashing and signed media links (Backend Guide §13).

Privacy (CLAUDE.md rule 10): only a keyed hash of the phone number is ever stored. OTPs are kept only as keyed
hashes. Media links are HMAC-signed and expire (voice audio: 24 h).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from jose import JWTError, jwt

from app.core.config import get_settings

_DIGITS = re.compile(r"\D+")


def normalise_phone(phone: str) -> str:
    """Indian mobile numbers to E.164 digits: '+91-99999 99999' or '09999999999' -> '919999999999'."""
    digits = _DIGITS.sub("", phone)
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        digits = "91" + digits
    if not 11 <= len(digits) <= 15:
        raise ValueError("not a valid phone number")
    return digits


def hash_phone(phone: str, secret: str | None = None) -> str:
    """HMAC-SHA256(PHONE_HASH_SECRET, normalised number), hex. Same number in any format -> same hash."""
    key = (secret if secret is not None else get_settings().PHONE_HASH_SECRET).encode("utf-8")
    return hmac.new(key, normalise_phone(phone).encode("ascii"), hashlib.sha256).hexdigest()


# ---------------------------------------------------------------- JWT (§13: access 15 min + refresh)
JWT_ALGORITHM = "HS256"
TokenType = Literal["access", "refresh"]


class InvalidToken(Exception):
    """Bad signature, expired, wrong type or malformed."""


@dataclass(frozen=True)
class TokenClaims:
    sub: str
    type: TokenType
    jti: str
    iat: int
    exp: int


def create_token(
    user_id: str, token_type: TokenType, *, now: datetime | None = None, ttl: timedelta | None = None
) -> tuple[str, TokenClaims]:
    s = get_settings()
    issued = (now or datetime.now(UTC)).replace(microsecond=0)
    if ttl is None:
        ttl = (
            timedelta(minutes=s.ACCESS_TOKEN_MIN)
            if token_type == "access"
            else timedelta(days=s.REFRESH_TOKEN_DAYS)
        )
    claims = TokenClaims(
        sub=user_id,
        type=token_type,
        jti=secrets.token_hex(16),
        iat=int(issued.timestamp()),
        exp=int((issued + ttl).timestamp()),
    )
    token = jwt.encode(
        {"sub": claims.sub, "type": claims.type, "jti": claims.jti, "iat": claims.iat, "exp": claims.exp},
        s.JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )
    return token, claims


def decode_token(token: str, expected_type: TokenType) -> TokenClaims:
    try:
        data: dict[str, Any] = jwt.decode(token, get_settings().JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except JWTError as exc:  # includes ExpiredSignatureError
        raise InvalidToken(str(exc)) from exc
    try:
        claims = TokenClaims(
            sub=str(data["sub"]),
            type=data["type"],
            jti=str(data["jti"]),
            iat=int(data["iat"]),
            exp=int(data["exp"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidToken("malformed token") from exc
    if claims.type != expected_type:
        raise InvalidToken(f"expected a {expected_type} token")
    return claims


# ---------------------------------------------------------------- OTP
def _derived_key(purpose: str) -> bytes:
    """Separate keys per purpose from JWT_SECRET, so an OTP hash can never verify as a media signature."""
    return hmac.new(
        get_settings().JWT_SECRET.encode("utf-8"), purpose.encode("ascii"), hashlib.sha256
    ).digest()


def generate_otp(digits: int = 6) -> str:
    return f"{secrets.randbelow(10**digits):0{digits}d}"


def hash_otp(phone_hash: str, code: str) -> str:
    """Keyed hash of the code, bound to the phone: Redis never holds a usable OTP."""
    return hmac.new(_derived_key("otp"), f"{phone_hash}:{code}".encode(), hashlib.sha256).hexdigest()


def otp_matches(phone_hash: str, code: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_otp(phone_hash, code), stored_hash)


def hash_address(address: str) -> str:
    """Keyed hash of a client address, for rate-limit keys: Redis never holds the address itself."""
    return hmac.new(_derived_key("address"), address.encode(), hashlib.sha256).hexdigest()[:32]


# ---------------------------------------------------------------- signed media links
class InvalidMediaLink(Exception):
    def __init__(self, message: str, *, expired: bool = False) -> None:
        super().__init__(message)
        self.expired = expired


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign_media_path(rel_path: str, expires_at: int) -> str:
    """Token for GET /media/{token}: base64url("<rel_path>|<unix expiry>") + "." + HMAC-SHA256."""
    payload = _b64e(f"{rel_path}|{expires_at}".encode())
    sig = _b64e(hmac.new(_derived_key("media"), payload.encode("ascii"), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def verify_media_token(token: str, *, now: int | None = None) -> str:
    """Return the relative path, or raise InvalidMediaLink (bad signature, malformed or expired)."""
    payload, sep, sig = token.partition(".")
    if not sep or not payload or not sig:
        raise InvalidMediaLink("malformed link")
    expected = _b64e(hmac.new(_derived_key("media"), payload.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        raise InvalidMediaLink("invalid signature")
    try:
        rel_path, _, exp = _b64d(payload).decode("utf-8").rpartition("|")
        expires_at = int(exp)
    except (ValueError, UnicodeDecodeError) as exc:
        raise InvalidMediaLink("malformed link") from exc
    if (int(time.time()) if now is None else now) >= expires_at:
        raise InvalidMediaLink("link expired", expired=True)
    return rel_path
