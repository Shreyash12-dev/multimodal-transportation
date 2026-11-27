"""Application settings read from the environment / .env (Backend Guide §4, Doc 2 §8)."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ModelName = Literal["crowd", "delay", "eta", "safety", "lastmile", "fare", "rank"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # General
    APP_ENV: Literal["dev", "test", "staging", "prod"] = "dev"
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:8081", "http://localhost:19006"]
    )

    # ML serving and stubs (true = use the rule-based stub)
    MODEL_BASE_URL: str = "http://localhost:9000"
    MODEL_TIMEOUT_MS: int = 300
    USE_STUB_CROWD: bool = True
    USE_STUB_DELAY: bool = True
    USE_STUB_ETA: bool = True
    USE_STUB_SAFETY: bool = True
    USE_STUB_LASTMILE: bool = True
    USE_STUB_FARE: bool = True  # docs say false; true until ml-serving is up (PROGRESS.md)
    USE_STUB_RANK: bool = True

    # Services
    OTP_URL: str = "http://localhost:8080"
    OTP_TIMEOUT_MS: int = 400  # route planner budget (Backend Guide §12); mode-set queries run in parallel
    OTP_NUM_ITINERARIES: int = 5
    OTP_WARMUP: bool = True  # one background warm-up query set at API startup
    REDIS_URL: str = "redis://localhost:6379/0"
    DATABASE_URL: str = "postgresql+psycopg://travel:travel@localhost:5432/travel"

    # External keys (never committed)
    LLM_PROVIDER: str = "none"
    LLM_MODEL: str = ""
    LLM_API_KEY: str = ""
    TRAFFIC_API_KEY: str = ""
    WEATHER_API_KEY: str = ""
    TRANSITLAND_API_KEY: str = ""
    FCM_SERVER_KEY: str = ""

    # Language service
    ASR_URL: str = "http://localhost:9100/asr"
    TRANSLATE_URL: str = "http://localhost:9100/translate"
    TTS_URL: str = "http://localhost:9100/tts"

    # Auth
    JWT_SECRET: str = "change-me-dev-only"
    SERVICE_TOKEN: str = "change-me-dev-only"
    PHONE_HASH_SECRET: str = "change-me-dev-only"  # HMAC key for users.phone_hash (never store raw numbers)
    DEMO_MODE: bool = True
    DEMO_OTP: str = "123456"

    # Decision parameters
    DEFAULT_SLACK_MIN: int = 15
    CALIBRATED_P_ON_TIME: bool = False
    CROWD_WEIGHT_THRESHOLD: float = 0.15
    MAX_EXTRA_WAIT_MIN: int = 10
    WALK_SPEED_M_PER_MIN: float = 80.0
    MIN_P_ON_TIME: float = Field(default=0.7, ge=0.0, le=1.0)

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, v: object) -> object:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    def use_stub(self, model: ModelName) -> bool:
        flag: bool = getattr(self, f"USE_STUB_{model.upper()}")
        return flag


@lru_cache
def get_settings() -> Settings:
    return Settings()
