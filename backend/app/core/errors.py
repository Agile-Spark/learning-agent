"""Unified error body and exception mapping (architecture 02 §4)."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import error_code_var

REQUEST_ID_STATE_KEY = "request_id"
REQUEST_ID_HEADER = "X-Request-ID"
ERROR_CODE_STATE_KEY = "error_code"
# Mirrored on error responses so ObservabilityMiddleware can log the real code
# across BaseHTTPMiddleware's request/context split (503 is not always sandbox).
ERROR_CODE_HEADER = "X-Error-Code"


def _set_error_code(request: Request, code: str) -> None:
    """Stash machine error code for access logs / metrics (5xx).

    Uses contextvars so BaseHTTPMiddleware outer/inner request split still works.
    Also mirrors onto ``request.state`` for non-middleware readers.
    """
    error_code_var.set(code)
    setattr(request.state, ERROR_CODE_STATE_KEY, code)


class ErrorBody(BaseModel):
    """Inner ``error`` object shared by all API failures."""

    code: str = Field(
        description="Machine-readable error code (see architecture 02 §4).",
        examples=["NOT_FOUND", "UNAUTHENTICATED", "NOT_IMPLEMENTED"],
    )
    message: str = Field(
        description="Human-readable explanation safe to show in client UX.",
        examples=["Resource not found"],
    )
    request_id: str = Field(
        description="Correlation id for logs and support.",
        examples=["req_01hxyz"],
    )
    details: dict[str, Any] = Field(
        default_factory=dict,
        description="Optional structured context (field errors, conflict keys, …).",
    )


class ErrorResponse(BaseModel):
    """Top-level error envelope returned by every failed HTTP response."""

    error: ErrorBody


class AppError(Exception):
    """Application error mapped to the unified JSON error body."""

    def __init__(
        self,
        *,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}
        super().__init__(message)


def not_implemented(feature: str) -> AppError:
    """Return a standard 501 stub for routes not yet implemented."""
    return AppError(
        code="NOT_IMPLEMENTED",
        message=f"{feature} is not implemented yet (T0.2 contract stub).",
        status_code=501,
        details={"feature": feature},
    )


def get_request_id(request: Request) -> str:
    """Read request_id set by middleware (fallback for edge cases)."""
    value = getattr(request.state, REQUEST_ID_STATE_KEY, None)
    if isinstance(value, str) and value:
        return value
    header = request.headers.get(REQUEST_ID_HEADER)
    if header:
        return header
    return "req_unknown"


def _error_json(
    *,
    status_code: int,
    code: str,
    message: str,
    request_id: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorBody(
            code=code,
            message=message,
            request_id=request_id,
            details=details or {},
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(),
        headers={
            REQUEST_ID_HEADER: request_id,
            ERROR_CODE_HEADER: code,
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global handlers that always emit ``ErrorResponse``."""

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        _set_error_code(request, exc.code)
        return _error_json(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            request_id=get_request_id(request),
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        # Architecture 02 §4: validation → 400 VALIDATION_ERROR.
        _set_error_code(request, "VALIDATION_ERROR")
        return _error_json(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Request validation failed",
            request_id=get_request_id(request),
            details={"errors": exc.errors()},
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        code_by_status = {
            401: "UNAUTHENTICATED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "VERSION_CONFLICT",
            422: "STATE_TRANSITION_DENIED",
            429: "RATE_LIMITED",
            501: "NOT_IMPLEMENTED",
            502: "UPSTREAM_MODEL_ERROR",
            503: "SERVICE_UNAVAILABLE",
            504: "UPSTREAM_TIMEOUT",
        }
        code = code_by_status.get(exc.status_code, "HTTP_ERROR")
        _set_error_code(request, code)
        message = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        return _error_json(
            status_code=exc.status_code,
            code=code,
            message=message,
            request_id=get_request_id(request),
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        # Avoid leaking internal exception text to clients.
        _ = exc
        _set_error_code(request, "INTERNAL_ERROR")
        return _error_json(
            status_code=500,
            code="INTERNAL_ERROR",
            message="An unexpected error occurred",
            request_id=get_request_id(request),
        )


# Shared OpenAPI response declarations for stub / authenticated routes.
OPENAPI_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {
        "model": ErrorResponse,
        "description": "Unauthenticated (`UNAUTHENTICATED`).",
    },
    403: {
        "model": ErrorResponse,
        "description": (
            "Forbidden (`FORBIDDEN`) or CSRF validation failed (`CSRF_FAILED`)."
        ),
    },
    404: {
        "model": ErrorResponse,
        "description": "Not found or not visible to subject (`NOT_FOUND`).",
    },
    409: {
        "model": ErrorResponse,
        "description": (
            "Version conflict (`VERSION_CONFLICT`) or idempotency conflict "
            "(`IDEMPOTENCY_CONFLICT`)."
        ),
    },
    422: {
        "model": ErrorResponse,
        "description": (
            "State transition denied (`STATE_TRANSITION_DENIED`) or "
            "learner role missing (`ROLE_REQUIRED`)."
        ),
    },
    429: {
        "model": ErrorResponse,
        "description": "Rate limited (`RATE_LIMITED`).",
    },
    502: {
        "model": ErrorResponse,
        "description": "Upstream model failure (`UPSTREAM_MODEL_ERROR`).",
    },
    503: {
        "model": ErrorResponse,
        "description": (
            "Model gateway not configured (`MODEL_CONFIG_MISSING`) or "
            "dependency unavailable (`REDIS_UNAVAILABLE` / `SANDBOX_UNAVAILABLE`)."
        ),
    },
    504: {
        "model": ErrorResponse,
        "description": "Upstream timeout (`UPSTREAM_TIMEOUT`).",
    },
    501: {
        "model": ErrorResponse,
        "description": "Contract stub not implemented (`NOT_IMPLEMENTED`).",
    },
}
