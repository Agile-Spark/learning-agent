"""FastAPI application factory."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Response
from fastapi.openapi.utils import get_openapi

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import ErrorResponse, register_exception_handlers
from app.core.logging import configure_logging
from app.core.metrics import METRICS_CONTENT_TYPE, render_metrics
from app.core.middleware import ObservabilityMiddleware, RequestIdMiddleware
from app.core.otel import setup_otel

OPENAPI_TAGS: list[dict[str, str]] = [
    {"name": "health", "description": "Liveness and readiness probes."},
    {"name": "me", "description": "Authenticated user, profile, and read-only points."},
    {"name": "goals", "description": "Learning goals, diagnosis, and plan confirmation."},
    {
        "name": "classroom",
        "description": (
            "Socratic classroom threads and SSE. Voice is out of P0; "
            "explicit help follows hard Dial→讲解 rule."
        ),
    },
    {"name": "practices", "description": "Practice sessions and sandbox runs."},
    {"name": "data_rights", "description": "Export and deletion request status."},
]

API_VERSION = "0.1.0"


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
        description=(
            "LearningAgent API. OpenAPI is the contract source for frontend Zod "
            "and Mingjing contract tests. Many P0 business routes are 501 stubs "
            "until later tasks; schemas are frozen."
        ),
    )
    # Starlette: last added = outermost. RequestId must wrap Observability.
    app.add_middleware(
        ObservabilityMiddleware,
        metrics_enabled=settings.metrics_enabled,
    )
    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_prefix)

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
        # Document machine codes including NOT_IMPLEMENTED (T0.2 stubs).
        schemas["ErrorCode"] = {
            "type": "string",
            "description": "Machine-readable error codes (architecture 02 §4 + T0.2).",
            "enum": [
                "VALIDATION_ERROR",
                "UNAUTHENTICATED",
                "FORBIDDEN",
                "NOT_FOUND",
                "VERSION_CONFLICT",
                "IDEMPOTENCY_CONFLICT",
                "STATE_TRANSITION_DENIED",
                "RATE_LIMITED",
                "UPSTREAM_MODEL_ERROR",
                "SANDBOX_UNAVAILABLE",
                "UPSTREAM_TIMEOUT",
                "GOAL_NOT_CONFIRMED",
                "COURSE_VERSION_FROZEN",
                "MASTERY_LOW_CONFIDENCE",
                "QUOTA_EXCEEDED",
                "DELETION_IN_PROGRESS",
                "NOT_IMPLEMENTED",
                "INTERNAL_ERROR",
                "HTTP_ERROR",
            ],
        }
        app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = custom_openapi  # type: ignore[method-assign]
    return app


app = create_app()
