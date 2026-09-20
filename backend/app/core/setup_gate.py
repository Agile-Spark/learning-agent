"""Block learning APIs until new-user setup is finished."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.auth import get_current_principal
from app.core.config import get_settings
from app.core.errors import REQUEST_ID_HEADER, get_request_id
from app.core.users import get_user_store

_LEARNING_SUFFIXES = (
    "/goals",
    "/classroom",
    "/practices",
    "/courses",
    "/me/profile",
    "/me/points",
    "/me/mastery",
    "/me/badges",
    "/me/practices",
)


def _is_learning_path(path: str) -> bool:
    prefix = get_settings().api_prefix.rstrip("/")
    for suffix in _LEARNING_SUFFIXES:
        base = f"{prefix}{suffix}"
        if path == base or path.startswith(base + "/"):
            return True
    return False


class SetupRequiredMiddleware(BaseHTTPMiddleware):
    """Authenticated but unfinished accounts get 403 SETUP_REQUIRED on learning APIs."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if not _is_learning_path(request.url.path):
            return await call_next(request)
        principal = await get_current_principal(request, get_settings())
        if principal is None:
            return await call_next(request)
        user = get_user_store().get(principal.user_id)
        if user is not None and user.setup_completed_at is not None:
            return await call_next(request)
        request_id = get_request_id(request)
        return JSONResponse(
            status_code=403,
            content={
                "error": {
                    "code": "SETUP_REQUIRED",
                    "message": "Finish account setup before using learning features",
                    "request_id": request_id,
                    "details": {},
                }
            },
            headers={REQUEST_ID_HEADER: request_id},
        )
