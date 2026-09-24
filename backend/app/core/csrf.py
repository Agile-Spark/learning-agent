"""CSRF Double Submit enforcement for cookie-session mutating requests."""

from __future__ import annotations

import secrets
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.auth import CSRF_HEADER
from app.core.config import get_settings
from app.core.errors import REQUEST_ID_HEADER, REQUEST_ID_STATE_KEY, get_request_id
from app.core.logging import error_code_var

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})

# Bootstrap auth has no prior CSRF cookie; health/docs are non-session.
# Bootstrap auth remains exempt; retired paths reach the router's 404 response.
_CSRF_EXEMPT_SUFFIXES = (
    "/auth/register",
    "/auth/login",
    "/auth/dev/login",
    "/auth/email-codes",
    "/auth/email-codes/verify",
    "/auth/password-resets",
    "/health/live",
    "/health/ready",
)


def _is_exempt(path: str) -> bool:
    if path in {"/metrics", "/openapi.json", "/docs", "/redoc", "/favicon.ico"}:
        return True
    if path.startswith("/api/v2/internal/classroom/"):
        return True
    return any(path.endswith(suffix) for suffix in _CSRF_EXEMPT_SUFFIXES)


class CsrfMiddleware(BaseHTTPMiddleware):
    """Require ``X-CSRF-Token`` == CSRF cookie on POST/PUT/PATCH/DELETE."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if (
            request.method in _SAFE_METHODS
            or not request.url.path.startswith("/api/v2/")
            or _is_exempt(request.url.path)
        ):
            return await call_next(request)

        settings = get_settings()
        cookie_token = request.cookies.get(settings.csrf_cookie_name)
        header_token = request.headers.get(CSRF_HEADER)
        if (
            not cookie_token
            or not header_token
            or not secrets.compare_digest(cookie_token, header_token)
        ):
            error_code_var.set("CSRF_FAILED")
            request_id = getattr(request.state, REQUEST_ID_STATE_KEY, None)
            if not isinstance(request_id, str) or not request_id:
                request_id = get_request_id(request)
            return JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": "CSRF_FAILED",
                        "message": "CSRF token missing or mismatch",
                        "request_id": request_id,
                        "details": {"header": CSRF_HEADER},
                    }
                },
                headers={REQUEST_ID_HEADER: request_id},
            )

        return await call_next(request)
