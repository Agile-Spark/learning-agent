"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Response
from fastapi.openapi.utils import get_openapi

from app.adapters.db.engine import init_engine
from app.api.v2 import api_v2_router
from app.core.classroom import init_classroom_stores
from app.core.config import get_settings
from app.core.credentials import init_credential_store
from app.core.csrf import CsrfMiddleware
from app.core.errors import ErrorResponse, register_exception_handlers
from app.core.goal_profiles import init_goal_profile_store
from app.core.goals import init_goal_store
from app.core.logging import configure_logging
from app.core.metrics import METRICS_CONTENT_TYPE, render_metrics
from app.core.middleware import ObservabilityMiddleware, RequestIdMiddleware
from app.core.otel import setup_otel
from app.core.profiles import init_profile_store
from app.core.rate_limit import SlidingWindowRateLimiter, set_login_rate_limiter
from app.core.session import get_session_store_backend, init_session_store
from app.core.setup_gate import SetupRequiredMiddleware
from app.core.users import init_user_store

OPENAPI_TAGS: list[dict[str, str]] = [
    {"name": "health", "description": "Liveness and readiness probes."},
    {
        "name": "auth",
        "description": (
            "Email/password register and login with HttpOnly Cookie + CSRF. "
            "Production OIDC is out of MVP-5.1 scope. ``/auth/dev/login`` is removed."
        ),
    },
    {
        "name": "me",
        "description": (
            "Authenticated user, profile, read-only points, badges (T7.2), "
            "and mastery map (T5.3 frozen; never promises skip)."
        ),
    },
    {"name": "goals", "description": "Learning goals, diagnosis, and plan confirmation."},
    {
        "name": "project",
        "description": (
            "Completion project stages for active goals (T7.1). "
            "Deterministic acceptance; no untrusted code execution."
        ),
    },
    {
        "name": "courses",
        "description": (
            "Published curriculum versions (T3.1). Content may be skeleton stubs "
            "until T3.2; import via `python -m app.cli import-course`."
        ),
    },
    {
        "name": "classroom",
        "description": (
            "Socratic classroom threads and SSE. Voice is out of P0; "
            "explicit help follows hard Dial→讲解 rule."
        ),
    },
    {
        "name": "classroom-v2",
        "description": (
            "RELEASE-1.0 Classroom v2 command surface (`/api/v2/classroom`). "
            "Idempotent run accept writes server-resolved task_semantics."
        ),
    },
    {
        "name": "dependency-jobs-v2",
        "description": (
            "RELEASE-1.0 OPS-C1 dependency model jobs (`/api/v2/dependency-jobs`). "
            "Application CAS; model success ≠ applied."
        ),
    },
    {
        "name": "practices",
        "description": (
            "Practice sessions, code snapshots, and sandbox runs (T6.2 mock / "
            "T6.1 Job+E2B). POST .../runs returns 202."
        ),
    },
    {"name": "data_rights", "description": "Export and deletion (T8.1 process-local MVP)."},
]

API_VERSION = "0.1.0"

ERROR_CODE_ENUM: list[str] = [
    "VALIDATION_ERROR",
    "UNAUTHENTICATED",
    "FORBIDDEN",
    "CSRF_FAILED",
    "NOT_FOUND",
    "VERSION_CONFLICT",
    "IDEMPOTENCY_CONFLICT",
    "STATE_TRANSITION_DENIED",
    "ROLE_REQUIRED",
    "RATE_LIMITED",
    "EMAIL_ALREADY_REGISTERED",
    "INVALID_CREDENTIALS",
    "ACCOUNT_DISABLED",
    "SETUP_REQUIRED",
    "MAIL_UNAVAILABLE",
    "REDIS_UNAVAILABLE",
    "MODEL_CONFIG_MISSING",
    "MODEL_GRAY_DISABLED",
    "MODEL_BUDGET_CONFIG_MISSING",
    "MODEL_BUDGET_EXCEEDED",
    "MODEL_CAPABILITY_UNAVAILABLE",
    "MODEL_STRUCTURED_OUTPUT_UNSUPPORTED",
    "MODEL_OUTPUT_INVALID",
    "MODEL_OUTPUT_TRUNCATED",
    "MODEL_CONTRACT_MISMATCH",
    "MODEL_CONTRACT_UNKNOWN",
    "MODEL_REPAIR_EXHAUSTED",
    "MODEL_STREAMING_MODE_INVALID",
    "MODEL_STREAMING_UNSUPPORTED",
    "MODEL_STREAM_CANCELLED",
    "UPSTREAM_MODEL_ERROR",
    "UPSTREAM_BAD_REQUEST",
    "UPSTREAM_AUTH_ERROR",
    "UPSTREAM_RATE_LIMITED",
    "UPSTREAM_CONNECTION_ERROR",
    "SANDBOX_UNAVAILABLE",
    "PROVIDER_NOT_SENT",
    "PROVIDER_RESPONSE_INVALID",
    "ADMIT_REJECTED",
    "PLAN_INCOMPLETE",
    "PLAN_NOT_CONFIRMABLE",
    "PLAN_GENERATION_FAILED",
    "REFINE_LIMIT_REACHED",
    "MODEL_OUTPUT_REJECTED",
    "UPSTREAM_TIMEOUT",
    "GOAL_NOT_CONFIRMED",
    "COURSE_VERSION_FROZEN",
    "CURRICULUM_SCRIPT_MISSING",
    "RUN_IN_FLIGHT",
    "MASTERY_LOW_CONFIDENCE",
    "QUOTA_EXCEEDED",
    "DELETION_IN_PROGRESS",
    "NOT_IMPLEMENTED",
    "INTERNAL_ERROR",
    "HTTP_ERROR",
]


def _init_runtime_stores() -> None:
    settings = get_settings()
    init_engine(settings.database_url)
    init_user_store(database_url=settings.database_url)
    init_profile_store(database_url=settings.database_url)
    init_goal_store(database_url=settings.database_url)
    init_goal_profile_store(database_url=settings.database_url)
    init_classroom_stores(database_url=settings.database_url)
    from app.adapters.db.durable import bind_durable_records
    from app.adapters.sandbox.factory import assert_local_sandbox_startup

    bind_durable_records(database_url=settings.database_url)
    assert_local_sandbox_startup(settings)
    init_session_store(
        redis_url=settings.redis_url,
        persistence_strict=settings.is_persistence_strict,
    )
    from app.adapters.redis.notify import init_redis_notify
    from app.core.drill_fault import get_effective_drill_fault_mode
    from app.core.redis_fault import get_effective_redis_fault_mode

    init_redis_notify()
    # Resolve once at boot so staging/prod ignore is logged if mis-set.
    _ = get_effective_redis_fault_mode(settings)
    _ = get_effective_drill_fault_mode(settings)
    init_credential_store(
        redis_url=settings.redis_url,
        persistence_strict=settings.is_persistence_strict,
    )
    set_login_rate_limiter(
        SlidingWindowRateLimiter(
            limit=settings.auth_login_rate_limit,
            window_seconds=float(settings.auth_login_rate_window_seconds),
        )
    )


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    from app.workers.handlers.plan_generate import (
        start_plan_job_pump,
        stop_plan_job_pump,
    )
    from app.workers.handlers.sandbox_execute import (
        start_sandbox_job_pump,
        stop_sandbox_job_pump,
    )

    _init_runtime_stores()
    from app.core.drill_fault import log_armed_if_active as log_map_drill_armed
    from app.core.redis_fault import log_armed_if_active

    log_armed_if_active()
    log_map_drill_armed()
    start_plan_job_pump()
    start_sandbox_job_pump()
    try:
        yield
    finally:
        stop_plan_job_pump()
        stop_sandbox_job_pump()


def create_app() -> FastAPI:
    """Build and configure the ASGI application."""
    settings = get_settings()
    # L1 / K-02: api must not start with model or sandbox vendor secrets.
    from app.entrypoints.secret_matrix import assert_process_secret_matrix

    assert_process_secret_matrix(settings)
    configure_logging(level=settings.log_level, service=settings.service_name)
    setup_otel(
        enabled=settings.otel_enabled,
        service_name=settings.otel_service_name,
        exporter=settings.otel_exporter,
        endpoint=settings.otel_exporter_otlp_endpoint,
        sample_ratio=settings.otel_traces_sampler_arg,
    )

    app = FastAPI(
        title=settings.app_name,
        version=API_VERSION,
        openapi_tags=OPENAPI_TAGS,
        openapi_url="/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
        description=(
            "LearningAgent API. OpenAPI is the contract source for frontend Zod "
            "and Mingjing contract tests. Cookie sessions require CSRF "
            "(`X-CSRF-Token`) on state-changing methods. Session store backend "
            "is memory or Redis (see startup logs)."
        ),
    )
    # Starlette: last added = outermost.
    # Order (outer→inner): RequestId → Observability → CSRF → setup gate → routes.
    app.add_middleware(SetupRequiredMiddleware)
    app.add_middleware(CsrfMiddleware)
    app.add_middleware(
        ObservabilityMiddleware,
        metrics_enabled=settings.metrics_enabled,
    )
    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)
    app.include_router(api_v2_router, prefix="/api/v2")

    if settings.metrics_enabled:

        @app.get("/metrics", include_in_schema=False)
        def prometheus_metrics() -> Response:
            return Response(content=render_metrics(), media_type=METRICS_CONTENT_TYPE)

    def custom_openapi() -> dict[str, Any]:
        if app.openapi_schema is not None:
            return app.openapi_schema
        schema = get_openapi(
            title=app.title,
            version=app.version,
            openapi_version=app.openapi_version,
            description=app.description,
            routes=app.routes,
            tags=OPENAPI_TAGS,
        )
        components = schema.setdefault("components", {})
        schemas = components.setdefault("schemas", {})
        # Ensure ErrorResponse is always present for contract consumers.
        if "ErrorResponse" not in schemas:
            schemas["ErrorResponse"] = ErrorResponse.model_json_schema(
                ref_template="#/components/schemas/{model}"
            )
        schemas["ErrorCode"] = {
            "type": "string",
            "description": "Machine-readable error codes (architecture 02 §4 + T1.1/T1.2).",
            "enum": list(ERROR_CODE_ENUM),
        }
        # Document session cookie security scheme for consumers.
        security_schemes = components.setdefault("securitySchemes", {})
        security_schemes["SessionCookie"] = {
            "type": "apiKey",
            "in": "cookie",
            "name": settings.session_cookie_name,
            "description": (
                "HttpOnly BFF session cookie. Mutating requests also require "
                f"`X-CSRF-Token` matching the `{settings.csrf_cookie_name}` cookie."
            ),
        }
        app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = custom_openapi  # type: ignore[method-assign]
    # Eager init for non-lifespan contexts (TestClient may skip lifespan in older
    # starlette; TestClient with lifespan="on" runs it — still safe to call twice).
    _init_runtime_stores()
    _ = get_session_store_backend()
    return app


app = create_app()
