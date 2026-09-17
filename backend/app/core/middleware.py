"""ASGI middleware: request_id + structured access log + metrics + OTel span."""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from app.core.errors import (
    ERROR_CODE_HEADER,
    ERROR_CODE_STATE_KEY,
    REQUEST_ID_HEADER,
    REQUEST_ID_STATE_KEY,
)
from app.core.logging import (
    error_code_var,
    get_logger,
    request_id_var,
    route_var,
    trace_id_var,
)
from app.core.metrics import observe_request
from app.core.otel import (
    current_trace_id_hex,
    finalize_span,
    request_span,
)

logger = get_logger("learningagent.http")

_SKIP_METRICS_PATHS = frozenset({"/metrics", "/openapi.json", "/docs", "/redoc", "/favicon.ico"})

# Fallback when exception handlers set error_code_var in an inner BaseHTTPMiddleware
# task (contextvars do not reliably propagate outward).
_STATUS_ERROR_CODES: dict[int, str] = {
    400: "VALIDATION_ERROR",
    401: "UNAUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    409: "VERSION_CONFLICT",
    422: "STATE_TRANSITION_DENIED",
    429: "RATE_LIMITED",
    500: "INTERNAL_ERROR",
    501: "NOT_IMPLEMENTED",
    502: "UPSTREAM_MODEL_ERROR",
    # Neutral fallback — real 503s include MODEL_CONFIG_MISSING / REDIS_UNAVAILABLE /
    # SANDBOX_UNAVAILABLE; prefer X-Error-Code / request.state when present.
    503: "SERVICE_UNAVAILABLE",
    504: "UPSTREAM_TIMEOUT",
}


def _infer_error_code(
    status_code: int,
    current: str | None,
    *,
    response: Response | None = None,
    request: Request | None = None,
) -> str | None:
    if current:
        return current
    if response is not None:
        header = response.headers.get(ERROR_CODE_HEADER)
        if header and header.strip():
            return header.strip()
    if request is not None:
        state_code = getattr(request.state, ERROR_CODE_STATE_KEY, None)
        if isinstance(state_code, str) and state_code.strip():
            return state_code.strip()
    mapped = _STATUS_ERROR_CODES.get(status_code)
    if mapped:
        return mapped
    if status_code >= 500:
        return "HTTP_5XX"
    return None



def _new_request_id() -> str:
    return f"req_{uuid.uuid4().hex}"


def _resolve_request_id(request: Request) -> str:
    """Resolve correlation id from state, contextvars, or inbound header."""
    state_val = getattr(request.state, REQUEST_ID_STATE_KEY, None)
    if isinstance(state_val, str) and state_val.strip():
        return state_val.strip()
    ctx_val = request_id_var.get()
    if ctx_val:
        return ctx_val
    incoming = request.headers.get(REQUEST_ID_HEADER)
    if incoming and incoming.strip():
        return incoming.strip()
    return _new_request_id()


def _route_label(request: Request) -> str:
    """Prefer FastAPI route template; fall back to raw path."""
    route = request.scope.get("route")
    path = getattr(route, "path", None) if route is not None else None
    if isinstance(path, str) and path:
        return f"{request.method} {path}"
    return f"{request.method} {request.url.path}"


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Accept or generate ``X-Request-ID``; set state + contextvars for inner layers.

    BaseHTTPMiddleware copies the request for the inner app, so state alone is
    not enough — ``request_id_var`` bridges the outer/inner split.
    """

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming = request.headers.get(REQUEST_ID_HEADER)
        request_id = incoming.strip() if incoming and incoming.strip() else _new_request_id()
        setattr(request.state, REQUEST_ID_STATE_KEY, request_id)
        token = request_id_var.set(request_id)
        try:
            response = await call_next(request)
            response.headers[REQUEST_ID_HEADER] = request_id
            return response
        finally:
            request_id_var.reset(token)


class ObservabilityMiddleware(BaseHTTPMiddleware):
    """Emit JSON access log, Prometheus metrics, and optional OTel span.

    Must run *inside* ``RequestIdMiddleware`` (add Observability first, RequestId
    second in FastAPI so RequestId is outermost).
    """

    def __init__(self, app: ASGIApp, *, metrics_enabled: bool = True) -> None:
        super().__init__(app)
        self._metrics_enabled = metrics_enabled

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = _resolve_request_id(request)
        setattr(request.state, REQUEST_ID_STATE_KEY, request_id)

        route = _route_label(request)
        token_rid = request_id_var.set(request_id)
        token_route = route_var.set(route)
        token_trace = trace_id_var.set("")
        token_err = error_code_var.set(None)

        started = time.perf_counter()
        status_code = 500
        error_code: str | None = None
        response: Response | None = None

        try:
            with request_span(
                method=request.method,
                route=route,
                request_id=request_id,
            ) as span:
                trace_id = current_trace_id_hex() or ""
                if trace_id:
                    token_trace = trace_id_var.set(trace_id)

                try:
                    response = await call_next(request)
                    status_code = response.status_code
                    route = _route_label(request)
                    route_var.set(route)
                except Exception:
                    error_code = error_code_var.get() or "INTERNAL_ERROR"
                    raise
                finally:
                    if error_code is None:
                        error_code = error_code_var.get()
                    error_code = _infer_error_code(
                        status_code,
                        error_code,
                        response=response,
                        request=request,
                    )
                    finalize_span(
                        span,
                        status_code=status_code,
                        error_code=error_code,
                    )

            assert response is not None
            response.headers[REQUEST_ID_HEADER] = request_id
            return response
        finally:
            latency_ms = round((time.perf_counter() - started) * 1000, 3)
            path = request.url.path
            if self._metrics_enabled and path not in _SKIP_METRICS_PATHS:
                observe_request(
                    method=request.method,
                    route=route,
                    status_code=status_code,
                    latency_seconds=latency_ms / 1000.0,
                    error_code=error_code,
                )

            log_extra: dict[str, object] = {
                "request_id": request_id,
                "route": route,
                "latency_ms": latency_ms,
                "status_code": status_code,
                "method": request.method,
            }
            tid = trace_id_var.get()
            if tid:
                log_extra["trace_id"] = tid
            if error_code:
                log_extra["error_code"] = error_code

            logger.info("request_completed", extra=log_extra)

            request_id_var.reset(token_rid)
            route_var.reset(token_route)
            trace_id_var.reset(token_trace)
            error_code_var.reset(token_err)
