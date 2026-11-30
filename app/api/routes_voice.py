"""(+) POST /v1/voice/upload and GET /media/{signed} (Backend Guide §6, §13).

Upload: multipart field `file`, WAV or M4A (checked from the bytes), at most VOICE_MAX_BYTES (5 MB) and
VOICE_MAX_SECONDS (30 s). Saved under MEDIA_DIR/voice/<user_id>/ and returned as a signed audio_url valid for
24 h, which goes into POST /v1/plan (input_type voice) and is fetched by the language service. The link itself
is the credential, so GET /media needs no login. Files are deleted after 24 h by the worker.
"""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse

from app.api.deps import UserDep, user_limit
from app.core.config import get_settings
from app.core.errors import Forbidden, NotFound, PayloadTooLarge, UnsupportedMediaType, ValidationFailed
from app.core.logging import get_logger
from app.core.security import InvalidMediaLink, verify_media_token
from app.data import media
from app.schemas.response import VoiceUploadResponse
from app.utils.audio import CONTENT_TYPES, AudioError, AudioKind, inspect, sniff

router = APIRouter(tags=["voice"])
log = get_logger(__name__)

CHUNK = 64 * 1024


def _too_large() -> PayloadTooLarge:
    mb = get_settings().VOICE_MAX_BYTES / (1024 * 1024)
    return PayloadTooLarge(f"Audio must be {mb:g} MB or smaller")


@router.post(
    "/v1/voice/upload",
    response_model=VoiceUploadResponse,
    dependencies=[Depends(user_limit("voice", "VOICE_RATE_LIMIT_PER_MIN"))],
)
async def upload_voice(
    request: Request, user: UserDep, file: Annotated[UploadFile, File()]
) -> VoiceUploadResponse:
    s = get_settings()
    declared = request.headers.get("content-length")
    if (
        declared and declared.isdigit() and int(declared) > s.VOICE_MAX_BYTES + 64 * 1024
    ):  # multipart overhead
        raise _too_large()

    buf = bytearray()
    while chunk := await file.read(CHUNK):
        buf.extend(chunk)
        if len(buf) > s.VOICE_MAX_BYTES:
            raise _too_large()
    data = bytes(buf)
    if sniff(data) is None:
        raise UnsupportedMediaType("Audio must be WAV or M4A")
    try:
        info = inspect(data)
    except AudioError as exc:
        raise ValidationFailed(f"Could not read the audio: {exc}") from exc
    if info.duration_s > s.VOICE_MAX_SECONDS:
        raise ValidationFailed(f"Audio must be {s.VOICE_MAX_SECONDS:g} seconds or shorter")

    rel = await asyncio.to_thread(media.save_voice, user.id, info.kind, data)
    url, expires_at = media.signed_url(rel)
    log.info("voice_uploaded", extra={"bytes": len(data), "duration_s": info.duration_s, "kind": info.kind})
    return VoiceUploadResponse(
        audio_url=url, expires_at=expires_at, duration_s=info.duration_s, content_type=info.content_type
    )


@router.get("/media/{signed}", include_in_schema=False)
async def get_media(signed: str) -> FileResponse:
    try:
        rel = verify_media_token(signed)
    except InvalidMediaLink as exc:
        raise Forbidden("Link expired" if exc.expired else "Invalid link") from exc
    path = media.resolve(rel)
    if path is None:
        raise NotFound("Audio not found or already deleted")
    kind: AudioKind = "wav" if path.suffix == ".wav" else "m4a"
    return FileResponse(path, media_type=CONTENT_TYPES[kind], headers={"Cache-Control": "private, no-store"})
