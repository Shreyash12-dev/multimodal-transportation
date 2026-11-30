"""Application settings read from the environment / .env (Backend Guide §4, Doc 2 §8)."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ModelName = Literal["crowd", "delay", "eta", "safety", "lastmile", "fare", "rank"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # General
    APP_ENV: Literal["dev", "test", "staging", "prod"] = "dev"
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:8082", "http://localhost:19006"]
    )

    # ML serving and stubs (true = use the rule-based stub)
    MODEL_BASE_URL: str = "http://localhost:9001"
    MODEL_TIMEOUT_MS: int = 300
    USE_STUB_CROWD: bool = True
    USE_STUB_DELAY: bool = True
    USE_STUB_ETA: bool = True
    USE_STUB_SAFETY: bool = True
    USE_STUB_LASTMILE: bool = True
    USE_STUB_FARE: bool = True  # docs say false; true until ml-serving is up (PROGRESS.md)
    USE_STUB_RANK: bool = True

    # Services
    OTP_URL: str = "http://localhost:8081"  # one graph with all three cities (routing/all)
    # Optional router per city, when a city is served from its own graph; empty = OTP_URL
    OTP_URL_PUNE: str = ""
    OTP_URL_MUMBAI: str = ""
    OTP_URL_NASHIK: str = ""
    OTP_TIMEOUT_MS: int = 400  # route planner budget (Backend Guide §12); mode-set queries run in parallel
    # How long the searches that carry the answer may run past that budget before the plan gives up on them
    OTP_HARD_TIMEOUT_MS: int = 1200
    OTP_NUM_ITINERARIES: int = 5
    OTP_WARMUP: bool = True  # background warm-up queries at API startup, retried until OTP answers
    REFERENCE_WARMUP: bool = True  # open the first DB connection + load holidays at API startup
    REDIS_URL: str = "redis://localhost:6380/0"
    DATABASE_URL: str = "postgresql+psycopg://travel:travel@localhost:5433/travel"

    # External keys (never committed)
    # LLM: provider-agnostic (app/clients/llm_client.py). anthropic = official SDK; openai = any
    # OpenAI-compatible chat-completions endpoint (LLM_BASE_URL, e.g. a self-hosted vLLM / Ollama); none = off
    # (text requests then ask a clarifying question, explanations use the templates).
    LLM_PROVIDER: Literal["none", "anthropic", "openai"] = "none"
    LLM_MODEL: str = ""  # empty: claude-opus-5-5 (anthropic); required for openai
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = ""  # optional override of the provider's API address
    LLM_PARSE_TIMEOUT_MS: int = 600  # Backend Guide §12 conversation budget
    LLM_EXPLAIN_TIMEOUT_MS: int = 900  # wording; capped by what is left of the 1.8 s deadline
    LLM_EFFORT: Literal["low", "medium", "high"] = "low"  # anthropic output_config.effort
    LLM_TRANSLATE_INPUT: bool = False  # translate hi / mr text to English for an English-only parser model
    TRAFFIC_API_KEY: str = ""
    WEATHER_API_KEY: str = ""
    TRANSITLAND_API_KEY: str = ""
    FCM_SERVER_KEY: str = ""  # legacy FCM API (shut down by Google); unused, kept so old .env files load
    # Push: FCM HTTP v1 with a Firebase service account (JSON key file). Empty = push is a logged no-op.
    FCM_SERVICE_ACCOUNT_FILE: str = ""
    FCM_PROJECT_ID: str = ""  # default: project_id from the service account file
    PUSH_TIMEOUT_MS: int = 3000

    # Language service
    ASR_URL: str = "http://localhost:9100/asr"
    TRANSLATE_URL: str = "http://localhost:9100/translate"
    TTS_URL: str = "http://localhost:9100/tts"
    ASR_TIMEOUT_MS: int = 6000  # not part of the 1.8 s planning budget (the deadline starts after ASR)
    ASR_MIN_CONFIDENCE: float = 0.3  # below: ask the user to type (the transcript is still echoed)
    TRANSLATE_TIMEOUT_MS: int = 800
    TTS_TIMEOUT_MS: int = 4000  # runs in the background; the response waits only for what is left of 1.8 s

    # Auth
    JWT_SECRET: str = "change-me-dev-only"
    SERVICE_TOKEN: str = "change-me-dev-only"
    PHONE_HASH_SECRET: str = "change-me-dev-only"  # HMAC key for users.phone_hash (never store raw numbers)
    DEMO_MODE: bool = True
    DEMO_OTP: str = "123456"
    ACCESS_TOKEN_MIN: int = 15  # Backend Guide §13
    REFRESH_TOKEN_DAYS: int = 30
    OTP_TTL_S: int = 300  # hashed OTP kept 5 min in Redis
    OTP_MAX_ATTEMPTS: int = 5  # wrong codes per OTP before it is discarded
    OTP_REQUESTS_PER_15_MIN: int = 5  # OTP sends per phone number
    SMS_PROVIDER: str = "none"  # none = no real SMS; only DEMO_MODE logins work (PROGRESS "Needs from user")
    PLAN_RATE_LIMIT_PER_MIN: int = 30  # Backend Guide §6
    # Other limits (docs/SECURITY.md). Per user and minute:
    VOICE_RATE_LIMIT_PER_MIN: int = 10
    FEEDBACK_RATE_LIMIT_PER_MIN: int = 20  # crowd taps train the crowd model: no flooding
    BOOK_RATE_LIMIT_PER_MIN: int = 20
    PLACES_RATE_LIMIT_PER_MIN: int = 120  # called while the user types
    # Per client address and 15 minutes. Generous: a college or office shares one address.
    OTP_REQUEST_IP_LIMIT_15_MIN: int = 30
    AUTH_IP_LIMIT_15_MIN: int = 120  # code checks and token refreshes
    MAX_BODY_BYTES: int = 64 * 1024  # JSON requests; voice uploads have VOICE_MAX_BYTES
    # Demo login (any phone number + DEMO_OTP) on a public server must be asked for explicitly
    ALLOW_DEMO_IN_PROD: bool = False

    # Voice uploads and signed media links (Backend Guide §6, §13)
    MEDIA_DIR: str = "media"
    PUBLIC_BASE_URL: str = "http://localhost:8001"  # audio_url = PUBLIC_BASE_URL/media/<signed>
    MEDIA_URL_TTL_S: int = 24 * 3600
    VOICE_MAX_BYTES: int = 5 * 1024 * 1024
    VOICE_MAX_SECONDS: float = 30.0

    # Geocoder fallback for /v1/places/suggest (OSM Nominatim-compatible). Usage policy: max 1 request/s,
    # identifying User-Agent, results cached 24 h, no bulk use. Prefer a self-hosted instance in production.
    GEOCODER_ENABLED: bool = True
    GEOCODER_URL: str = "https://nominatim.openstreetmap.org"
    GEOCODER_USER_AGENT: str = "travel-agent/0.1 (multimodal trip planner; Pune, Mumbai, Nashik)"
    GEOCODER_MIN_INTERVAL_S: float = 1.0
    GEOCODER_TIMEOUT_MS: int = 1500

    # Health probes (GET /health, voice_enabled in /v1/config)
    HEALTH_TIMEOUT_MS: int = 500

    # Weather (Open-Meteo forecast, CC BY 4.0; free tier non-commercial, WEATHER_API_KEY for the paid host).
    # Cached weather:{city}:{hour} 1 h; any failure gives the dry 27 °C default (Backend Guide §12).
    WEATHER_ENABLED: bool = True
    WEATHER_URL: str = "https://api.open-meteo.com/v1/forecast"
    WEATHER_TIMEOUT_MS: int = 300

    # Traffic ETA for road legs (api_eta_min). none / missing key = distance x hour-speed table and the
    # traffic_unavailable warning. Cached per corridor and 15-minute slot.
    TRAFFIC_PROVIDER: Literal["tomtom", "here", "none"] = "tomtom"
    TRAFFIC_TIMEOUT_MS: int = 300

    # Worker (Phase 10): raw data files for the ML person (Doc 1 D6, D8, D9) and the pollers
    RAW_DATA_DIR: str = "ml/TravelAI/01_data/raw"
    TRAFFIC_CORRIDORS_FILE: str = "worker/corridors.json"
    GTFS_RT_FEEDS: str = ""  # JSON list, see app/clients/gtfs_rt.py; empty = live bus poller off
    LIVE_DELAY_TTL_S: int = 600  # live:{trip_id} entries written by the GTFS-Realtime poller
    RCLONE_REMOTE: str = "gdrive"

    # Last-mile agent: an auto variant is added when a first/last walk exceeds the user's max_walk_m, or
    # this many metres when the user set no limit (low walking as a soft wish only raises the walk weight).
    AUTO_VARIANT_WALK_M: float = 1000.0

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

    @model_validator(mode="after")
    def _safe_in_prod(self) -> Settings:
        """A production API refuses to start with development settings."""
        if self.APP_ENV != "prod":
            return self
        weak = [
            k
            for k in ("JWT_SECRET", "SERVICE_TOKEN", "PHONE_HASH_SECRET")
            if getattr(self, k).startswith("change-me") or len(getattr(self, k)) < 32
        ]
        if weak:
            raise ValueError(f"set strong values (32+ chars) for {', '.join(weak)} in production")
        password = urlsplit(self.DATABASE_URL).password or ""
        if password in ("", "travel") or password.startswith("change-me"):
            raise ValueError("set a strong database password (POSTGRES_PASSWORD) in production")
        if any(not origin.startswith("https://") for origin in self.CORS_ORIGINS):
            raise ValueError("CORS_ORIGINS may only list https:// app origins in production")
        if not self.PUBLIC_BASE_URL.startswith("https://"):
            raise ValueError("PUBLIC_BASE_URL must be the public https:// address in production")
        if self.DEMO_MODE:
            if not self.ALLOW_DEMO_IN_PROD:
                raise ValueError(
                    "DEMO_MODE lets anyone who knows DEMO_OTP sign in as any phone number. "
                    "Set DEMO_MODE=false, or ALLOW_DEMO_IN_PROD=true for a private demo"
                )
            if self.DEMO_OTP == "123456" or len(self.DEMO_OTP) < 8:
                raise ValueError("a public demo needs its own 8-digit DEMO_OTP")
        return self

    @property
    def otp_city_urls(self) -> dict[str, str]:
        """City -> its own OTP router, for the cities that have one."""
        urls = {"pune": self.OTP_URL_PUNE, "mumbai": self.OTP_URL_MUMBAI, "nashik": self.OTP_URL_NASHIK}
        return {city: url for city, url in urls.items() if url}

    @property
    def lang_service_health_url(self) -> str:
        """http://host:9100/asr -> http://host:9100/health."""
        parts = urlsplit(self.ASR_URL)
        return urlunsplit((parts.scheme, parts.netloc, "/health", "", ""))

    def use_stub(self, model: ModelName) -> bool:
        flag: bool = getattr(self, f"USE_STUB_{model.upper()}")
        return flag


@lru_cache
def get_settings() -> Settings:
    return Settings()
