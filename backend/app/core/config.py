"""Application settings loaded from environment variables."""

import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# APP_ENV values treated as non-production for cookie Secure flag, etc.
LOCAL_LIKE_ENVS: frozenset[str] = frozenset({"local", "development", "dev", "test"})
PRODUCTION_ENVS: frozenset[str] = frozenset({"production", "prod"})

ModelGatewayMode = Literal["live", "fake", "recorded"]
_VALID_GATEWAY_MODES: frozenset[str] = frozenset({"live", "fake", "recorded"})
_PLACEHOLDER_SECRET_PREFIXES: tuple[str, ...] = (
    "replace-me",
    "placeholder",
    "changeme",
    "your-",
    "todo",
)

# backend/app/core/config.py → parents[2]=backend, parents[3]=repo root
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = Path(__file__).resolve().parents[3]


def _settings_env_files() -> tuple[str, ...] | None:
    """Load repo-root `.env` (docs Path A) then optional ``backend/.env``.

    Skip file loading when ``APP_ENV=test`` so pytest is not coupled to a
    developer's local Compose/LLM secrets (conftest sets APP_ENV=test early).
    """
    if os.environ.get("APP_ENV", "").strip().lower() == "test":
        return None
    files: list[str] = []
    for path in (_REPO_ROOT / ".env", _BACKEND_DIR / ".env"):
        if path.is_file():
            files.append(str(path))
    return tuple(files) or None


def is_placeholder_secret(value: str) -> bool:
    """True when API key looks like an .env.example placeholder (not a real secret)."""
    lowered = value.strip().lower()
    if not lowered:
        return True
    return any(lowered.startswith(prefix) for prefix in _PLACEHOLDER_SECRET_PREFIXES)


class Settings(BaseSettings):
    """Runtime configuration for API and worker processes."""

    def __init__(self, **values: Any) -> None:
        super().__init__(**values)

    model_config = SettingsConfigDict(
        env_file=_settings_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "LearningAgent API"
    app_env: str = "development"
    # Local / compose default listen port (host and container).
    api_port: int = 3001
    database_url: str | None = None
    redis_url: str | None = None
    # None → True when APP_ENV=local (forbid silent Memory / skipped DB ready).
    persistence_strict: bool | None = None

    # --- Auth / session (T1.1 / MVP-5.1) ---
    session_cookie_name: str = "la_session"
    csrf_cookie_name: str = "la_csrf"
    session_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    auth_login_rate_limit: int = Field(default=20, ge=1, le=1000)
    auth_login_rate_window_seconds: int = Field(default=60, ge=1, le=3600)
    # Password policy (镇岳 MUST).
    auth_password_min_length: int = Field(default=8, ge=8, le=128)
    auth_password_max_length: int = Field(default=128, ge=8, le=128)
    # Login still accepts legacy hashes up to auth_password_max_length.
    # Setup and reset use the product 8–16 rule in password_policy.py.

    # --- Mail (MVP-5.5). Secrets stay in the uncommitted root .env. ---
    # capture is for CI only. Local acceptance uses smtp.
    mail_transport: str | None = None
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_starttls: bool = True
    # Implicit TLS (port 465). Do not also use STARTTLS.
    smtp_ssl: bool = False
    # Browser origin for reset links (Next), not the API port.
    public_app_origin: str = "http://127.0.0.1:3000"

    # --- Model / LLM gateway (MVP-5.1 T-AI-1) ---
    # None → local/development → live; APP_ENV=test → fake. Never silent Fake under live.
    model_gateway_mode: str | None = None
    model_transport: str = "litellm"
    litellm_local_model_cost_map: bool = True
    local_direct_model_access: bool = False
    model_provider: str = "openai"
    model_output_enforcement: Literal["strict", "json_object"] = "strict"
    model_strict_json_schema: bool = False
    model_json_object: bool = True
    model_tool_call: bool = False
    model_content_parts: bool = False
    model_streaming_structured: bool = False
    model_max_schema_bytes: int = Field(default=64_000, ge=1_024, le=1_000_000)
    model_base_url: str | None = None
    model_api_key: str | None = None
    model_name: str | None = None
    model_name_profile_chat: str | None = None
    model_name_teaching_decision: str | None = None
    model_name_teaching_reply: str | None = None
    model_timeout_ms: int = Field(default=30_000, ge=1_000, le=300_000)
    model_timeout_ms_profile_chat: int | None = None
    model_timeout_ms_teaching_decision: int | None = Field(default=20_000)
    model_timeout_ms_teaching_reply: int | None = Field(default=30_000)
    model_max_output_tokens: int = Field(default=1024, ge=16, le=32_768)
    model_max_retries: int = Field(default=1, ge=0, le=5)
    model_daily_user_budget_usd: float | None = None
    model_max_cost_usd_per_request: float | None = None
    model_prompt_cost_usd_per_1k: float | None = Field(default=None, ge=0)
    model_completion_cost_usd_per_1k: float | None = Field(default=None, ge=0)
    model_log_prompt_preview: bool = False

    # --- Classroom admit gates (M7 / AC-M7-01; 云舟阶段②冻结 §6) ---
    # Production rollback: set both false, drain in-flight, do not reopen gray.
    la_admit_new_v2_thread: bool = True
    la_admit_new_execution_commands: bool = True

    # --- LangGraph checkpointer (IMP-13 / langgraph_runtime) ---
    # Independent DSN（可与业务库同实例，但 schema／事务边界独立）。
    # Unset → agent_worker 仅在 local/dev/test 回退 Memory（诚实日志）；prod 拒装。
    langgraph_database_url: str | None = None
    langgraph_runtime_schema: str = "langgraph_runtime"

    # --- Drill hooks (IMP-10 / F2a·F2b; local|dev|test only — staging/prod ignore) ---
    # off | notify (N: redis_notify only) | session (S: session authority fail-closed)
    # Never stop the whole Redis container to pretend F2a.
    la_drill_redis_fault: str = "off"

    # --- Drill hooks (IMP-15／16／17／21 / MAP; orthogonal to LA_DRILL_REDIS_FAULT) ---
    # off | accept_precommit | help_reply | ckpt_write |
    # accept_postcommit_lost | journal_write | worker_crash |
    # sse_disconnect | ckpt_incompat | stop_race |
    # tool_unknown (F1-b) | late_tool_result (SEC-3) — MAP-06；∪ H2
    la_drill_fault: str = "off"

    # --- Observability (T0.3) ---
    log_level: str = "INFO"
    # api | agent_worker | sandbox_worker (legacy "worker" deprecated)
    service_name: str = "api"
    # Local DX: honor ``LA_SKIP_SECRET_MATRIX=1`` from ``.env`` (Settings) as well
    # as process env. Prefer unset MODEL_*/E2B_* for api; skip is emergency only.
    la_skip_secret_matrix: bool = False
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
    sandbox_backend: str = "e2b"
    sandbox_provider: str | None = None
    e2b_api_key: str | None = None
    e2b_api_base_url: str = "https://api.e2b.app"
    e2b_template_id: str = "base"
    sandbox_result_ingest_token: str | None = None
    sandbox_result_ingest_base_url: str = "http://127.0.0.1:3001"
    sandbox_new_jobs_enabled: bool = False
    sandbox_hard_limits_verified: bool = False
    sandbox_cpu_limit_millicores: int | None = Field(default=None, ge=1, le=100_000)
    sandbox_memory_limit_mb: int | None = Field(default=None, ge=16, le=1_000_000)
    sandbox_disk_limit_mb: int | None = Field(default=None, ge=16, le=10_000_000)
    sandbox_process_limit: int | None = Field(default=None, ge=1, le=10_000)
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

    # MVP-5.4 product caps (opening does not consume the follow-up cap).
    diagnostic_followup_max: int = Field(default=5, ge=1, le=20)
    outline_optimize_max_rounds: int = Field(default=5, ge=1, le=20)
    goal_clarification_warning_at: int = Field(ge=1)
    goal_clarification_limit: int = Field(ge=1)
    goal_outline_adjustment_limit: int = Field(ge=1)
    goal_topic_completion_limit: int = Field(ge=1)
    goal_syllabus_json_repair_retries: int = Field(ge=0)
    goal_snapshot_ttl_seconds: int = Field(default=1800, ge=60, le=86400)
    goal_snapshot_owner_limit: int = Field(default=2, ge=1)
    goal_snapshot_row_limit: int = Field(default=200000, ge=1)
    goal_snapshot_bytes_limit: int = Field(default=33554432, ge=1024)
    goal_snapshot_global_bytes_limit: int = Field(default=2147483648, ge=1024)
    goal_read_only: bool = False
    # None → True when APP_ENV=test so unit tests observe generation without a worker.
    plan_generate_inline: bool | None = None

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

    @field_validator("model_gateway_mode", mode="before")
    @classmethod
    def _normalize_model_gateway_mode(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip().lower()
            return stripped or None
        return value

    @field_validator("model_provider", mode="before")
    @classmethod
    def _normalize_model_provider(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip().lower()
            return stripped or "openai"
        return value

    @field_validator("model_transport", mode="before")
    @classmethod
    def _normalize_model_transport(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip().lower()
            return stripped or "litellm"
        return value

    @field_validator("model_output_enforcement", mode="before")
    @classmethod
    def _normalize_model_output_enforcement(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower() or "strict"
        return value

    @field_validator("la_drill_redis_fault", mode="before")
    @classmethod
    def _normalize_drill_redis_fault(cls, value: object) -> object:
        if value is None:
            return "off"
        if isinstance(value, str):
            return value.strip().lower() or "off"
        return value

    @field_validator("la_drill_fault", mode="before")
    @classmethod
    def _normalize_drill_fault(cls, value: object) -> object:
        if value is None:
            return "off"
        if isinstance(value, str):
            return value.strip().lower() or "off"
        return value

    @model_validator(mode="after")
    def _resolve_defaults(self) -> Self:
        if self.goal_clarification_warning_at > self.goal_clarification_limit:
            raise ValueError(
                "GOAL_CLARIFICATION_WARNING_AT must not exceed GOAL_CLARIFICATION_LIMIT"
            )
        if self.persistence_strict is None:
            self.persistence_strict = self.app_env == "local"
        # Resolve inline worker default: mock → sync drain; e2b → external worker.
        if self.sandbox_inline_worker is None:
            backend = (self.sandbox_backend or self.sandbox_provider or "e2b").lower()
            self.sandbox_inline_worker = backend in {"", "mock"}
        if self.plan_generate_inline is None:
            # Tests drain inside the request. Local/dev leave the job queued and
            # the API lifespan pump consumes it; production uses the worker.
            self.plan_generate_inline = self.app_env == "test"

        # MODEL_GATEWAY_MODE: unset → test=fake; else live (local default).
        if self.model_gateway_mode is None:
            self.model_gateway_mode = "fake" if self.app_env == "test" else "live"
        if self.model_gateway_mode not in _VALID_GATEWAY_MODES:
            msg = (
                f"MODEL_GATEWAY_MODE must be one of "
                f"{sorted(_VALID_GATEWAY_MODES)}; got {self.model_gateway_mode!r}"
            )
            raise ValueError(msg)
        if self.app_env in PRODUCTION_ENVS and self.model_gateway_mode == "fake":
            msg = (
                "MODEL_GATEWAY_MODE=fake cannot be used when APP_ENV is production; "
                "refusing to start (MVP-5.1 T-AI-1 security gate)"
            )
            raise ValueError(msg)
        if self.model_log_prompt_preview and self.app_env in PRODUCTION_ENVS:
            msg = "MODEL_LOG_PROMPT_PREVIEW cannot be true when APP_ENV is production"
            raise ValueError(msg)

        # LA_DRILL_REDIS_FAULT（IMP-10a）：取值校验；prod 拒启；staging 忽略挂接。
        from app.core.redis_fault import normalize_drill_mode, resolve_effective_mode

        requested = normalize_drill_mode(self.la_drill_redis_fault, strict=True)
        if requested != "off" and self.app_env in PRODUCTION_ENVS:
            msg = (
                f"LA_DRILL_REDIS_FAULT={requested!r} cannot be used when "
                f"APP_ENV={self.app_env!r}; refusing to start (IMP-10a／R-OPS-09)"
            )
            raise ValueError(msg)
        # Store effective mode so mis-set staging remains off after load.
        self.la_drill_redis_fault = resolve_effective_mode(
            configured=requested,
            app_env=self.app_env,
        )

        # LA_DRILL_FAULT（IMP-15b／16b／17b／21c）：与 Redis 键正交；prod 拒启；staging 忽略。
        from app.core.drill_fault import (
            normalize_drill_fault_mode,
            resolve_effective_drill_fault_mode,
        )

        map_requested = normalize_drill_fault_mode(self.la_drill_fault, strict=True)
        if map_requested != "off" and self.app_env in PRODUCTION_ENVS:
            msg = (
                f"LA_DRILL_FAULT={map_requested!r} cannot be used when "
                f"APP_ENV={self.app_env!r}; refusing to start (IMP-15b／R-OPS-09)"
            )
            raise ValueError(msg)
        self.la_drill_fault = resolve_effective_drill_fault_mode(
            configured=map_requested,
            app_env=self.app_env,
        )
        return self

    @property
    def goal_quota_policy_snapshot(self) -> dict[str, int | str]:
        values = {
            "clarification_warning_at": self.goal_clarification_warning_at,
            "clarification_limit": self.goal_clarification_limit,
            "outline_adjustment_limit": self.goal_outline_adjustment_limit,
            "topic_completion_limit": self.goal_topic_completion_limit,
            "syllabus_json_repair_retries": self.goal_syllabus_json_repair_retries,
        }
        payload = json.dumps(values, sort_keys=True, separators=(",", ":"))
        return {
            **values,
            "fingerprint": hashlib.sha256(payload.encode("utf-8")).hexdigest(),
        }

    @property
    def effective_drill_redis_fault(self) -> Literal["off", "notify", "session"]:
        """Process-effective drill mode（已过门禁／coerce）。"""
        mode = (self.la_drill_redis_fault or "off").strip().lower()
        if mode in {"off", "notify", "session"}:
            return mode  # type: ignore[return-value]
        return "off"

    @property
    def effective_drill_fault(
        self,
    ) -> Literal[
        "off",
        "accept_precommit",
        "help_reply",
        "ckpt_write",
        "accept_postcommit_lost",
        "journal_write",
        "worker_crash",
        "sse_disconnect",
        "ckpt_incompat",
        "stop_race",
        "tool_unknown",
        "late_tool_result",
    ]:
        """Process-effective MAP drill mode（已过门禁／coerce）。"""
        mode = (self.la_drill_fault or "off").strip().lower()
        if mode in {
            "off",
            "accept_precommit",
            "help_reply",
            "ckpt_write",
            "accept_postcommit_lost",
            "journal_write",
            "worker_crash",
            "sse_disconnect",
            "ckpt_incompat",
            "stop_race",
            "tool_unknown",
            "late_tool_result",
        }:
            return mode  # type: ignore[return-value]
        return "off"

    @property
    def effective_model_gateway_mode(self) -> ModelGatewayMode:
        mode = (self.model_gateway_mode or "live").strip().lower()
        if mode not in _VALID_GATEWAY_MODES:
            return "live"
        return mode  # type: ignore[return-value]

    def model_name_for_role(self, role: str) -> str:
        overrides = {
            "profile_chat": self.model_name_profile_chat,
            "teaching_decision": self.model_name_teaching_decision,
            "teaching_reply": self.model_name_teaching_reply,
        }
        override = overrides.get(role)
        if override and override.strip():
            return override.strip()
        return (self.model_name or "").strip()

    def model_timeout_ms_for_role(self, role: str) -> int:
        overrides = {
            "profile_chat": self.model_timeout_ms_profile_chat,
            "teaching_decision": self.model_timeout_ms_teaching_decision,
            "teaching_reply": self.model_timeout_ms_teaching_reply,
        }
        override = overrides.get(role)
        if override is not None:
            return int(override)
        return int(self.model_timeout_ms)

    @property
    def is_persistence_strict(self) -> bool:
        return bool(self.persistence_strict)

    @property
    def effective_sandbox_backend(self) -> str:
        return (self.sandbox_backend or self.sandbox_provider or "e2b").strip().lower()

    @property
    def use_inline_sandbox_worker(self) -> bool:
        return bool(self.sandbox_inline_worker)

    @property
    def cookie_secure(self) -> bool:
        """Secure flag: false for local/development; true otherwise."""
        return self.app_env not in LOCAL_LIKE_ENVS

    @property
    def is_production(self) -> bool:
        return self.app_env in PRODUCTION_ENVS


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
