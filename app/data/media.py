"""(+) Local media store for voice uploads and spoken replies (MEDIA_DIR), with signed expiring links.

Layout: MEDIA_DIR/voice/<user_id>/<32 hex>.<wav|m4a> (uploads) and MEDIA_DIR/tts/<user_id>/<32 hex>.wav
(explanations spoken by the language service, Phase 9). A link is PUBLIC_BASE_URL/media/<token>, where the
token signs the relative path and an expiry (24 h, app.core.security.sign_media_path). Files are deleted
after 24 h by the worker (purge_voice_media) and at once by Delete my data (delete_user_media).

Object storage later: keep the same relative paths as object keys and swap save/open/delete; links stay
the same.
"""

from __future__ import annotations

import re
import secrets
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Final

from app.core.config import get_settings
from app.core.security import sign_media_path
from app.utils.audio import AudioKind
from app.utils.time import IST

VOICE_DIR: Final = "voice"
TTS_DIR: Final = "tts"
MEDIA_DIRS: Final = (VOICE_DIR, TTS_DIR)
REL_PATH_RE: Final = re.compile(r"^(voice|tts)/u_[A-Za-z0-9]+/[0-9a-f]{32}\.(wav|m4a)$")
_USER_ID_RE: Final = re.compile(r"^u_[A-Za-z0-9]+$")


def media_root() -> Path:
    return Path(get_settings().MEDIA_DIR).resolve()


def save_voice(user_id: str, kind: AudioKind, data: bytes, folder: str = VOICE_DIR) -> str:
    """Write the file; returns its relative path."""
    if not _USER_ID_RE.match(user_id) or folder not in MEDIA_DIRS:
        raise ValueError("bad user id or folder")
    rel = f"{folder}/{user_id}/{secrets.token_hex(16)}.{kind}"
    path = media_root() / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)
    return rel


def signed_url(rel_path: str, *, now: float | None = None) -> tuple[str, datetime]:
    s = get_settings()
    expires = int(now if now is not None else time.time()) + s.MEDIA_URL_TTL_S
    token = sign_media_path(rel_path, expires)
    return f"{s.PUBLIC_BASE_URL.rstrip('/')}/media/{token}", datetime.fromtimestamp(expires, IST)


def resolve(rel_path: str) -> Path | None:
    """Absolute path of an existing media file, or None. Rejects anything outside the voice layout."""
    if not REL_PATH_RE.match(rel_path):
        return None
    root = media_root()
    path = (root / rel_path).resolve()
    if root not in path.parents or not path.is_file():
        return None
    return path


def save_tts(user_id: str, data: bytes) -> str:
    """A spoken explanation (WAV) for the user; same 24 h life as uploads."""
    return save_voice(user_id, "wav", data, TTS_DIR)


def delete_user_media(user_id: str) -> int:
    """Delete my data: remove every voice and TTS file of the user. Returns the number of files removed."""
    if not _USER_ID_RE.match(user_id):
        return 0
    n = 0
    for kind in MEDIA_DIRS:
        folder = media_root() / kind / user_id
        if folder.is_dir():
            n += sum(1 for p in folder.iterdir() if p.is_file())
            shutil.rmtree(folder, ignore_errors=True)
    return n


def purge_voice_media(max_age_s: int | None = None, *, now: float | None = None) -> int:
    """Delete voice and TTS files older than max_age_s (default MEDIA_URL_TTL_S = 24 h), and empty folders."""
    age = get_settings().MEDIA_URL_TTL_S if max_age_s is None else max_age_s
    cutoff = (time.time() if now is None else now) - age
    removed = 0
    for kind in MEDIA_DIRS:
        removed += _purge(media_root() / kind, cutoff)
    return removed


def _purge(base: Path, cutoff: float) -> int:
    if not base.is_dir():
        return 0
    removed = 0
    for folder in base.iterdir():
        if not folder.is_dir():
            continue
        for f in folder.iterdir():
            if f.is_file() and f.stat().st_mtime < cutoff:
                f.unlink(missing_ok=True)
                removed += 1
        if not any(folder.iterdir()):
            folder.rmdir()
    return removed
