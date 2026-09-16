"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# APP_ENV values that allow the development login route.
DEV_LOGIN_ENVS: frozenset[str] = frozenset({"local", "development", "dev", "test"})
# Hard-deny set: AUTH_DEV_LOGIN_ENABLED must never be true here (fail-fast).
PRODUCTION_ENVS: frozenset[str] = frozenset({"production", "prod"})


class Settings(BaseSettings):
    """Runtime configuration for API and worker processes."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "LearningAgent API"
    app_env: str = "development"
    api_prefix: str = "/api/v1"
    # Local / compose default listen port (host and container).
    api_port: int = 3001
    # Optional until DB adapters land; unused by live/ready skeleton.
    database_url: str | None = None
    redis_url: str | None = None

    # --- Auth / session (T1.1) ---
    session_cookie_name: str = "la_session"
    csrf_cookie_name: str = "la_csrf"
    session_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    # None → derive from APP_ENV ∈ DEV_LOGIN_ENVS.
    auth_dev_login_enabled: bool | None = None
    auth_login_rate_limit: int = Field(default=20, ge=1, le=1000)
    auth_login_rate_window_seconds: int = Field(default=60, ge=1, le=3600)

    # --- Observability (T0.3) ---
    log_level: str = "INFO"
    service_name: str = "api"
    metrics_enabled: bool = True
    # OTEL: off by default for local noise; enable via OTEL_ENABLED=true.
    otel_enabled: bool = False
    otel_service_name: str = "learningagent-api"
    # none | console | otlp
    otel_exporter: str = "none"
    # OTLP HTTP traces endpoint, e.g. http://127.0.0.1:4318/v1/traces
    otel_exporter_otlp_endpoint: str | None = None
    otel_traces_sampler_arg: float = 1.0

    @field_validator("app_env", mode="before")
    @classmethod
    def _normalize_app_env(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @model_validator(mode="after")
    def _resolve_dev_login(self) -> Self:
        if self.auth_dev_login_enabled is None:
            self.auth_dev_login_enabled = self.app_env in DEV_LOGIN_ENVS
        # T1.1 / 镇岳: production must never ship with mock login, even if mis-set.
        if self.app_env in PRODUCTION_ENVS and self.auth_dev_login_enabled:
            msg = (
                "AUTH_DEV_LOGIN_ENABLED cannot be true when APP_ENV is production; "
                "refusing to start (T1.1 security gate)"
            )
            raise ValueError(msg)
        return self

    @property
    def cookie_secure(self) -> bool:
        """Secure flag: false for local/development; true otherwise."""
        return self.app_env not in {"local", "development"}

    @property
    def is_dev_login_enabled(self) -> bool:
        return bool(self.auth_dev_login_enabled)

    @property
    def is_production(self) -> bool:
        return self.app_env in PRODUCTION_ENVS


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
