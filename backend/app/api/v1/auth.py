"""Auth routes: development login + logout (T1.1)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from app.api.v1.schemas import MeResponse
from app.core.auth import (
    Principal,
    clear_session_cookies,
    create_session,
    new_user_id,
    require_user,
    set_session_cookies,
)
from app.core.config import Settings, get_settings
from app.core.errors import OPENAPI_ERROR_RESPONSES, AppError, ErrorResponse
from app.core.rate_limit import get_login_rate_limiter
from app.core.session import get_session_store
from app.core.users import get_user_store

router = APIRouter(tags=["auth"])
dev_router = APIRouter(tags=["auth"])

AUTH_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **OPENAPI_ERROR_RESPONSES,
    403: {
        "model": ErrorResponse,
        "description": "CSRF failed (`CSRF_FAILED`) or forbidden.",
    },
    429: {
        "model": ErrorResponse,
        "description": "Rate limited (`RATE_LIMITED`).",
    },
}


class DevLoginRequest(BaseModel):
    """Development-only login body (not available in production/staging)."""

    user_id: str | None = Field(
        default=None,
        description="Optional stable user id; generated as usr_… when omitted.",
        examples=["usr_dev_alice"],
    )
    display_name: str | None = Field(default=None, examples=["Alice"])
    email: str | None = Field(default=None, examples=["alice@example.com"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


@dev_router.post(
    "/auth/dev/login",
    response_model=MeResponse,
    responses=AUTH_ERROR_RESPONSES,
    summary="Development login (non-production only)",
    description=(
        "Creates a BFF session cookie + CSRF cookie for local/dev/test. "
        "Not mounted when APP_ENV is production or staging."
    ),
)
def dev_login(
    body: DevLoginRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> MeResponse:
    if not settings.is_dev_login_enabled:
        raise AppError(
            code="NOT_FOUND",
            message="Not found",
            status_code=404,
        )

    limiter = get_login_rate_limiter()
    ip = _client_ip(request)
    user_key = body.user_id or "anonymous"
    if not limiter.hit(f"ip:{ip}") or not limiter.hit(f"user:{user_key}:{ip}"):
        raise AppError(
            code="RATE_LIMITED",
            message="Too many login attempts; try again later",
            status_code=429,
        )

    user_id = body.user_id.strip() if body.user_id and body.user_id.strip() else new_user_id()
    user = get_user_store().upsert(
        user_id,
        display_name=body.display_name,
        email=body.email,
    )
    session = create_session(user_id=user.user_id, settings=settings)
    set_session_cookies(response, session=session, settings=settings)
    return MeResponse(
        user_id=user.user_id,
        display_name=user.display_name,
        email=user.email,
        workspace_id=user.user_id,
    )


@router.post(
    "/auth/logout",
    status_code=204,
    responses={
        **AUTH_ERROR_RESPONSES,
        204: {"description": "Session revoked and cookies cleared."},
    },
    summary="Logout and revoke session",
    description="Requires authentication and CSRF header `X-CSRF-Token`.",
)
def logout(
    response: Response,
    principal: Principal = Depends(require_user),
    settings: Settings = Depends(get_settings),
) -> Response:
    get_session_store().revoke(principal.session_id)
    clear_session_cookies(response, settings=settings)
    return Response(status_code=204)
