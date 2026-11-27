"""(+) Push notifications through Firebase Cloud Messaging HTTP v1 (Backend Guide §9 Agent 9 step 3).

Auth: a Firebase service account (FCM_SERVICE_ACCOUNT_FILE, the JSON key). The client signs a JWT with the
account's private key (RS256), exchanges it at the account's token_uri for an OAuth2 access token (scope
firebase.messaging, about 1 h, cached until 1 min before expiry), then POSTs one message per device token:
    POST https://fcm.googleapis.com/v1/projects/{project_id}/messages:send
    {"message": {"token", "notification": {"title", "body"}, "data": {...strings},
                 "android": {"priority": "high"}}}
Not configured -> no-op with a log line (PushResult.configured = false). Never raises. Tokens FCM reports as
unregistered (404 / UNREGISTERED / INVALID_ARGUMENT on the token) come back in PushResult.invalid_tokens so
the caller can delete them.
The payload never carries personal data beyond the alert itself (booking id, type, action).
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import httpx
from jose import jwt

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

log = get_logger(__name__)

SCOPE: Final = "https://www.googleapis.com/auth/firebase.messaging"
SEND_URL: Final = "https://fcm.googleapis.com/v1/projects/{project}/messages:send"
TOKEN_LIFETIME_S: Final = 3600
REFRESH_EARLY_S: Final = 60
INVALID_TOKEN_CODES: Final = ("UNREGISTERED", "INVALID_ARGUMENT")


@dataclass
class PushResult:
    configured: bool
    sent: int = 0
    failed: int = 0
    invalid_tokens: list[str] = field(default_factory=list)


@dataclass
class PushClient:
    settings: Settings = field(default_factory=get_settings)
    http: httpx.AsyncClient | None = None
    clock: Any = time.time
    _account: dict[str, Any] | None = None
    _token: tuple[str, float] | None = None  # (access token, expiry epoch)

    def account(self) -> dict[str, Any] | None:
        if self._account is None and self.settings.FCM_SERVICE_ACCOUNT_FILE:
            try:
                self._account = json.loads(
                    Path(self.settings.FCM_SERVICE_ACCOUNT_FILE).read_text(encoding="utf-8")
                )
            except (OSError, ValueError) as exc:
                log.error("fcm_service_account_unreadable", extra={"error": type(exc).__name__})
                return None
        return self._account

    @property
    def project_id(self) -> str:
        acc = self.account() or {}
        return self.settings.FCM_PROJECT_ID or str(acc.get("project_id") or "")

    @property
    def configured(self) -> bool:
        acc = self.account()
        return bool(acc and acc.get("private_key") and acc.get("client_email") and self.project_id)

    def _http(self) -> httpx.AsyncClient:
        if self.http is None:
            self.http = httpx.AsyncClient(timeout=self.settings.PUSH_TIMEOUT_MS / 1000)
        return self.http

    async def access_token(self) -> str:
        now = float(self.clock())
        if self._token is not None and self._token[1] - REFRESH_EARLY_S > now:
            return self._token[0]
        acc = self.account() or {}
        token_uri = str(acc.get("token_uri") or "https://oauth2.googleapis.com/token")
        claims = {
            "iss": acc["client_email"],
            "scope": SCOPE,
            "aud": token_uri,
            "iat": int(now),
            "exp": int(now) + TOKEN_LIFETIME_S,
        }
        assertion = jwt.encode(claims, acc["private_key"], algorithm="RS256")
        r = await self._http().post(
            token_uri,
            data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion},
        )
        r.raise_for_status()
        body = r.json()
        self._token = (str(body["access_token"]), now + float(body.get("expires_in", TOKEN_LIFETIME_S)))
        return self._token[0]

    async def send(
        self, tokens: Sequence[str], title: str, body: str, data: Mapping[str, Any] | None = None
    ) -> PushResult:
        if not tokens:
            return PushResult(configured=self.configured)
        if not self.configured:
            log.info("push_not_configured", extra={"devices": len(tokens), "title": title})
            return PushResult(configured=False)
        try:
            access = await self.access_token()
        except Exception as exc:  # auth failure: nothing sent, never raise
            log.error("fcm_auth_failed", extra={"error": type(exc).__name__})
            return PushResult(configured=True, failed=len(tokens))
        url = SEND_URL.format(project=self.project_id)
        payload_data = {k: str(v) for k, v in (data or {}).items() if v is not None}

        async def one(token: str) -> str:
            message = {
                "message": {
                    "token": token,
                    "notification": {"title": title, "body": body},
                    "data": payload_data,
                    "android": {"priority": "high"},
                }
            }
            try:
                r = await self._http().post(url, json=message, headers={"Authorization": f"Bearer {access}"})
            except httpx.HTTPError as exc:
                log.warning("fcm_send_failed", extra={"error": type(exc).__name__})
                return "failed"
            if r.status_code == 200:
                return "sent"
            text = r.text
            if r.status_code == 404 or any(code in text for code in INVALID_TOKEN_CODES):
                return "invalid"
            log.warning("fcm_send_failed", extra={"status": r.status_code})
            return "failed"

        outcomes = await asyncio.gather(*(one(t) for t in tokens))
        return PushResult(
            configured=True,
            sent=outcomes.count("sent"),
            failed=outcomes.count("failed"),
            invalid_tokens=[t for t, o in zip(tokens, outcomes, strict=True) if o == "invalid"],
        )

    async def aclose(self) -> None:
        if self.http is not None:
            await self.http.aclose()


_client: PushClient | None = None


def get_push_client() -> PushClient:
    global _client
    if _client is None:
        _client = PushClient()
    return _client
