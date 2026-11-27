"""(+) SMS delivery for login OTPs.

No provider is integrated yet (SMS_PROVIDER=none): outside DEMO_MODE an OTP request fails with 503 instead of
pretending a code was sent. Integrating a DLT-registered Indian SMS provider is listed in PROGRESS.md
"Needs from user". The phone number is passed only to the provider, never logged.
"""

from __future__ import annotations

from app.core.config import get_settings
from app.core.errors import ServiceUnavailable


async def send_otp(phone_e164_digits: str, code: str) -> None:
    provider = get_settings().SMS_PROVIDER.lower()
    if provider in ("", "none"):
        raise ServiceUnavailable("SMS login is not available yet. Use the demo login.")
    raise ServiceUnavailable(f"SMS provider {provider!r} is not supported")
