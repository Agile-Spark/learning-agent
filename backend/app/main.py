"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Response
from fastapi.openapi.utils import get_openapi

from app.api.v1 import auth as auth_routes
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.csrf import CsrfMiddleware
from app.core.errors import ErrorResponse, register_exception_handlers
from app.core.logging import configure_logging
from app.core.metrics import METRICS_CONTENT_TYPE, render_metrics
from app.core.middleware import ObservabilityMiddleware, RequestIdMiddleware
from app.core.otel import setup_otel
from app.core.rate_limit import SlidingWindowRateLimiter, set_login_rate_limiter
from app.core.session import get_session_store_backend, init_session_store

OPENAPI_TAGS: list[dict[str, str]] = [
    {"name": "health", "description": "Liveness and readiness probes."},
    {
        "name": "auth",
        "description": (
            "Session login/logout. Development login is only mounted for "
            "local/development/dev/test; production IdP is out of T1.1 scope."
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
    "UPSTREAM_MODEL_ERROR",
    "SANDBOX_UNAVAILABLE",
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


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    init_session_store(redis_url=settings.redis_url)
    set_login_rate_limiter(
        SlidingWindowRateLimiter(
            limit=settings.auth_login_rate_limit,
            window_seconds=float(settings.auth_login_rate_window_seconds),
        )
    )
    yield


def create_app() -> FastAPI:
    """Build and configure the ASGI application."""
    settings = get_settings()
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
    # Order (outer→inner): RequestId → Observability → CSRF → routes.
    app.add_middleware(CsrfMiddleware)
    app.add_middleware(
        ObservabilityMiddleware,
        metrics_enabled=settings.metrics_enabled,
    )
    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_prefix)
    # Defense in depth: never mount mock login on production (Settings also fail-fast).
    if settings.is_dev_login_enabled and not settings.is_production:
        # Mounted on the app (not the shared api_router) so create_app is idempotent.
        app.include_router(auth_routes.dev_router, prefix=settings.api_prefix)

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
    init_session_store(redis_url=settings.redis_url)
    _ = get_session_store_backend()
    return app


app = create_app()
