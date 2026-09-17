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

    # --- Sandbox / Job (T6.1) ---
    # Prefer SANDBOX_BACKEND; SANDBOX_PROVIDER kept as alias for 云舟 specs.
    sandbox_backend: str = "mock"
    sandbox_provider: str | None = None
    e2b_api_key: str | None = None
    e2b_api_base_url: str = "https://api.e2b.app"
    e2b_template_id: str = "base"
    sandbox_new_jobs_enabled: bool = True
    sandbox_timeout_seconds: int = Field(default=30, ge=5, le=120)
    sandbox_output_max_chars: int = Field(default=2000, ge=256, le=65536)
    # None → True when backend is mock (preserve T6.2 sync 202); False for e2b.
    sandbox_inline_worker: bool | None = None
    sandbox_worker_poll_seconds: float = Field(default=0.5, ge=0.05, le=30.0)
    sandbox_job_lease_ttl_seconds: int = Field(default=60, ge=10, le=600)
    sandbox_job_max_attempts: int = Field(default=3, ge=1, le=10)
    # Quota placeholders (云舟 §5 — staging 草案初值)
    sandbox_quota_user_runs_per_day: int = Field(default=50, ge=1, le=100_000)
    sandbox_quota_global_runs_per_day: int = Field(default=500, ge=1, le=1_000_000)
    sandbox_quota_user_concurrent: int = Field(default=2, ge=1, le=100)

    # --- Data rights (T8.1) ---
    # Authenticated download TTL (architecture ≤15m). No long-lived token in URL.
    data_export_download_ttl_seconds: int = Field(default=900, ge=60, le=900)
    # Process-local: advance export/deletion inline so tests need no Worker.
    data_rights_inline_process: bool = True

    @field_validator("app_env", mode="before")
    @classmethod
    def _normalize_app_env(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("sandbox_backend", "sandbox_provider", mode="before")
    @classmethod
    def _normalize_sandbox_backend_fields(cls, value: object) -> object:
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
        # Resolve inline worker default: mock → sync drain; e2b → external worker.
        if self.sandbox_inline_worker is None:
            backend = (self.sandbox_backend or self.sandbox_provider or "mock").lower()
            self.sandbox_inline_worker = backend in {"", "mock"}
        return self

    @property
    def effective_sandbox_backend(self) -> str:
        return (self.sandbox_backend or self.sandbox_provider or "mock").strip().lower()

    @property
    def use_inline_sandbox_worker(self) -> bool:
        return bool(self.sandbox_inline_worker)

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
