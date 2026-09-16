"""Application settings loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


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


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
