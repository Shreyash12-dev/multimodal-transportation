"""Lazy model holder shared by the ASR, translation and TTS engines.

A model loads once (first use, or in the background at startup with LANG_PRELOAD). A model that fails to load
stays "failed" with its error; its endpoint answers 503 model_unavailable and the API falls back (Backend
Guide §12). Heavy imports (torch, transformers, faster_whisper) happen only inside the loaders, so the service
starts and /health answers even without them.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any, Generic, TypeVar

log = logging.getLogger("lang_service")

T = TypeVar("T")


class ModelUnavailable(RuntimeError):
    """The model could not be loaded (missing package, download blocked, out of memory ...)."""


class Lazy(Generic[T]):
    def __init__(self, name: str, loader: Callable[[], T]) -> None:
        self.name = name
        self._loader = loader
        self._lock = threading.Lock()
        self._value: T | None = None
        self.error: str | None = None

    @property
    def state(self) -> str:
        if self._value is not None:
            return "loaded"
        return "failed" if self.error else "not_loaded"

    def get(self) -> T:
        if self._value is not None:
            return self._value
        with self._lock:
            if self._value is None:
                if self.error is not None:
                    raise ModelUnavailable(f"{self.name}: {self.error}")
                try:
                    self._value = self._loader()
                    log.info("model_loaded", extra={"model": self.name})
                except Exception as exc:  # never crash the service: report and answer 503
                    self.error = f"{type(exc).__name__}: {exc}"[:300]
                    log.error("model_load_failed", extra={"model": self.name, "error": self.error})
                    raise ModelUnavailable(f"{self.name}: {self.error}") from exc
        return self._value

    def reset(self) -> None:
        with self._lock:
            self._value, self.error = None, None

    def set(self, value: Any) -> None:
        """Tests: put a ready (fake) model in place."""
        self._value, self.error = value, None
