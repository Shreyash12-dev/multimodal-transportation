"""Language service settings (environment variables; defaults suit a CPU-only machine)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _bool(name: str, default: bool) -> bool:
    return _env(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class LangSettings:
    # ASR: faster-whisper (CTranslate2). "small" on CPU int8 (~0.5 GB RAM); "medium" / "large-v3" on a GPU.
    asr_model: str = field(default_factory=lambda: _env("ASR_MODEL_SIZE", "small"))
    asr_device: str = field(default_factory=lambda: _env("ASR_DEVICE", "cpu"))  # cpu | cuda | auto
    asr_compute_type: str = field(default_factory=lambda: _env("ASR_COMPUTE_TYPE", "int8"))  # float16 on GPU
    asr_beam_size: int = field(default_factory=lambda: int(_env("ASR_BEAM_SIZE", "1")))
    # Translation: IndicTrans2 distilled 200M checkpoints (AI4Bharat, MIT). en->indic and indic->en.
    mt_en_indic: str = field(
        default_factory=lambda: _env("TRANSLATE_EN_INDIC_MODEL", "ai4bharat/indictrans2-en-indic-dist-200M")
    )
    mt_indic_en: str = field(
        default_factory=lambda: _env("TRANSLATE_INDIC_EN_MODEL", "ai4bharat/indictrans2-indic-en-dist-200M")
    )
    mt_device: str = field(default_factory=lambda: _env("TRANSLATE_DEVICE", "cpu"))
    mt_beams: int = field(default_factory=lambda: int(_env("TRANSLATE_BEAMS", "3")))
    # TTS: Indic Parler-TTS (AI4Bharat, Apache-2.0) when TTS_ENGINE=parler and it loads; espeak-ng otherwise.
    tts_engine: str = field(default_factory=lambda: _env("TTS_ENGINE", "parler"))  # parler | espeak
    tts_model: str = field(default_factory=lambda: _env("TTS_MODEL", "ai4bharat/indic-parler-tts"))
    tts_device: str = field(default_factory=lambda: _env("TTS_DEVICE", "cpu"))
    tts_dir: Path = field(default_factory=lambda: Path(_env("TTS_DIR", "/data/tts")))
    tts_ttl_s: int = field(default_factory=lambda: int(_env("TTS_TTL_S", str(24 * 3600))))
    tts_max_chars: int = field(default_factory=lambda: int(_env("TTS_MAX_CHARS", "600")))
    # Load every model in the background at startup (first requests are not slow); false = on first use.
    preload: bool = field(default_factory=lambda: _bool("LANG_PRELOAD", True))
    max_audio_bytes: int = 5 * 1024 * 1024
    fetch_timeout_s: float = 5.0


def get_settings() -> LangSettings:
    return LangSettings()
