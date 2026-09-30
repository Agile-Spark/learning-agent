"""Operational switch for new-schema compatible Goal read-only rollback."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import get_settings
from app.core.errors import ERROR_CODE_HEADER, REQUEST_ID_HEADER, AppError, get_request_id


def assert_goal_writes_enabled() -> None:
    if get_settings().goal_read_only:
        raise AppError(
            code="GOAL_READ_ONLY",
            message="Learning goals are temporarily read-only",
            status_code=503,
        )


def is_goal_write_request(method: str, path: str) -> bool:
    if method.upper() in {"GET", "HEAD", "OPTIONS"}:
        return False
    bases = (
        "/api/v2/goals",
        "/api/v2/classroom",
        "/api/v2/internal/classroom",
        "/api/v2/dependency-jobs",
        "/api/v2/practices",
    )
    return any(path == base or path.startswith(base + "/") for base in bases)


class GoalReadOnlyMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if not get_settings().goal_read_only or not is_goal_write_request(
            request.method, request.url.path
        ):
            return await call_next(request)
        request_id = get_request_id(request)
        return JSONResponse(
            status_code=503,
            content={
                "error": {
                    "code": "GOAL_READ_ONLY",
                    "message": "Learning goals are temporarily read-only",
                    "request_id": request_id,
                    "details": {},
                }
            },
            headers={REQUEST_ID_HEADER: request_id, ERROR_CODE_HEADER: "GOAL_READ_ONLY"},
        )
