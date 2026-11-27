"""Security helpers. Privacy (CLAUDE.md rule 10): only a keyed hash of the phone number is ever stored."""

from __future__ import annotations

import hashlib
import hmac
import re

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
