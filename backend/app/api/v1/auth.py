"""Auth routes: register / login / logout (MVP-5.1). ``dev/login`` removed."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator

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
from app.core.logging import get_logger
from app.core.password import hash_password, verify_password_or_dummy
from app.core.rate_limit import get_login_rate_limiter
from app.core.session import SessionStoreUnavailableError, get_session_store
from app.core.users import (
    USER_STATUS_ACTIVE,
    EmailAlreadyRegisteredError,
    get_user_store,
    normalize_email,
)

router = APIRouter(tags=["auth"])
logger = get_logger("learningagent.auth")

AUTH_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **OPENAPI_ERROR_RESPONSES,
    403: {
        "model": ErrorResponse,
        "description": (
            "CSRF failed (`CSRF_FAILED`), account disabled (`ACCOUNT_DISABLED`), "
            "or forbidden."
        ),
    },
    409: {
        "model": ErrorResponse,
        "description": "Email already registered (`EMAIL_ALREADY_REGISTERED`).",
    },
    429: {
        "model": ErrorResponse,
        "description": "Rate limited (`RATE_LIMITED`).",
    },
}

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    display_name: str | None = Field(default=None, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def _strip_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def _strip_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


def _client_ip(request: Request) -> str:
    # Prefer direct client host; XFF only when a trusted proxy layer is present later.
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _enforce_rate_limit(*, ip: str, email: str) -> None:
    limiter = get_login_rate_limiter()
    normalized = normalize_email(email)
    if not limiter.hit(f"ip:{ip}") or not limiter.hit(f"email:{normalized}:{ip}"):
        raise AppError(
            code="RATE_LIMITED",
            message="Too many attempts; try again later",
            status_code=429,
        )


def _validate_password(password: str, settings: Settings) -> None:
    length = len(password)
    if length < settings.auth_password_min_length or length > settings.auth_password_max_length:
        raise AppError(
            code="VALIDATION_ERROR",
            message=(
                f"Password length must be between "
                f"{settings.auth_password_min_length} and "
                f"{settings.auth_password_max_length}"
            ),
            status_code=400,
            details={
                "field": "password",
                "min_length": settings.auth_password_min_length,
                "max_length": settings.auth_password_max_length,
            },
        )


def _me_response(*, user_id: str, display_name: str | None, email: str | None) -> MeResponse:
    return MeResponse(
        user_id=user_id,
        display_name=display_name,
        email=email,
        workspace_id=user_id,
    )


def _issue_session(
    *,
    response: Response,
    user_id: str,
    settings: Settings,
) -> None:
    store = get_session_store()
    # Session fixation: revoke prior sessions for this user when supported.
    revoke_for_user = getattr(store, "revoke_for_user", None)
    if callable(revoke_for_user):
        try:
            revoke_for_user(user_id)
        except SessionStoreUnavailableError as exc:
            raise AppError(
                code="REDIS_UNAVAILABLE",
                message="Session store unavailable",
                status_code=503,
            ) from exc
    try:
        session = create_session(user_id=user_id, settings=settings, store=store)
    except SessionStoreUnavailableError as exc:
        raise AppError(
            code="REDIS_UNAVAILABLE",
            message="Session store unavailable",
            status_code=503,
        ) from exc
    set_session_cookies(response, session=session, settings=settings)


@router.post(
    "/auth/register",
    response_model=MeResponse,
    status_code=201,
    responses=AUTH_ERROR_RESPONSES,
    summary="Register with email and password",
    description=(
        "Creates a user account and establishes a session (auto-login). "
        "CSRF exempt (no prior session)."
    ),
)
def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> MeResponse:
    _enforce_rate_limit(ip=_client_ip(request), email=str(body.email))
    _validate_password(body.password, settings)

    email = normalize_email(str(body.email))
    display_name = body.display_name
    if display_name is None or not display_name.strip():
        display_name = email.split("@", 1)[0]

    password_hash = hash_password(body.password)
    user_id = new_user_id()
    store = get_user_store()
    try:
        user = store.create(
            user_id,
            email=email,
            password_hash=password_hash,
            display_name=display_name,
        )
    except EmailAlreadyRegisteredError as exc:
        logger.info(
            "auth_register_conflict",
            extra={"event": "register_conflict"},
        )
        raise AppError(
            code="EMAIL_ALREADY_REGISTERED",
            message="Email already registered",
            status_code=409,
        ) from exc

    _issue_session(response=response, user_id=user.user_id, settings=settings)
    logger.info(
        "auth_register_success",
        extra={"event": "register", "user_id": user.user_id},
    )
    return _me_response(
        user_id=user.user_id,
        display_name=user.display_name,
        email=user.email,
    )


@router.post(
    "/auth/login",
    response_model=MeResponse,
    responses=AUTH_ERROR_RESPONSES,
    summary="Login with email and password",
    description="Validates credentials and sets session + CSRF cookies. CSRF exempt.",
)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> MeResponse:
    _enforce_rate_limit(ip=_client_ip(request), email=str(body.email))
    _validate_password(body.password, settings)

    email = normalize_email(str(body.email))
    store = get_user_store()
    user = store.get_by_email(email)
    ok = verify_password_or_dummy(
        password_hash=user.password_hash if user else None,
        password=body.password,
    )
    if user is None or not ok:
        logger.info("auth_login_failed", extra={"event": "login_failed"})
        raise AppError(
            code="INVALID_CREDENTIALS",
            message="Invalid email or password",
            status_code=401,
        )
    if user.status != USER_STATUS_ACTIVE:
        raise AppError(
            code="ACCOUNT_DISABLED",
            message="Account is disabled",
            status_code=403,
        )

    # Session fixation: always mint a new session id (镇岳 MUST).
    _issue_session(response=response, user_id=user.user_id, settings=settings)
    logger.info(
        "auth_login_success",
        extra={"event": "login_success", "user_id": user.user_id},
    )
    return _me_response(
        user_id=user.user_id,
        display_name=user.display_name,
        email=user.email,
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
    try:
        get_session_store().revoke(principal.session_id)
    except SessionStoreUnavailableError as exc:
        raise AppError(
            code="REDIS_UNAVAILABLE",
            message="Session store unavailable",
            status_code=503,
        ) from exc
    clear_session_cookies(response, settings=settings)
    logger.info(
        "auth_logout",
        extra={"event": "logout", "user_id": principal.user_id},
    )
    return Response(status_code=204)


@router.post(
    "/auth/dev/login",
    include_in_schema=False,
    summary="Removed (MVP-5.1)",
    description="Development login was removed. Use /auth/register or /auth/login.",
)
def dev_login_gone() -> None:
    """Permanently unavailable in all environments (product Q3 / 镇岳 AC-09)."""
    raise AppError(
        code="NOT_FOUND",
        message="Not found",
        status_code=410,
    )
