"""Auth routes: register / login / logout (MVP-5.1). ``dev/login`` removed."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.api.v1.schemas import MeResponse
from app.core.auth import (
    Principal,
    clear_session_cookies,
    create_session,
    get_current_principal,
    new_user_id,
    require_user,
    set_session_cookies,
)
from app.core.config import Settings, get_settings
from app.core.credentials import (
    EMAIL_CODE_TTL_SECONDS,
    CredentialStoreUnavailableError,
    get_credential_store,
    new_email_code,
)
from app.core.errors import OPENAPI_ERROR_RESPONSES, AppError, ErrorResponse
from app.core.logging import get_logger
from app.core.mailer import MailMessage, get_mailer
from app.core.password import verify_password, verify_password_or_dummy
from app.core.password_policy import passwords_match, validate_setup_password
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

class EmailCodeRequest(BaseModel):
    email: EmailStr
    scene: str = Field(pattern="^(login|register)$")

    @field_validator("email", mode="before")
    @classmethod
    def _strip_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class EmailCodeVerifyRequest(EmailCodeRequest):
    code: str = Field(min_length=1, max_length=16)


class PasswordResetSubmitRequest(BaseModel):
    token: str = Field(min_length=1, max_length=512)
    password: str = Field(min_length=1, max_length=128)
    password_confirm: str = Field(min_length=1, max_length=128)


class SentResponse(BaseModel):
    sent: bool = True


class ResetPreviewResponse(BaseModel):
    valid: bool


class PasswordUpdatedResponse(BaseModel):
    password_updated: bool = True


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


def _me_from_user(user: Any) -> MeResponse:
    directions = list(getattr(user, "tech_directions", None) or [])
    completed = getattr(user, "setup_completed_at", None)
    return MeResponse(
        user_id=user.user_id,
        display_name=user.display_name,
        email=user.email,
        workspace_id=user.user_id,
        setup_complete=completed is not None,
        tech_directions=directions,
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
    include_in_schema=False,
    summary="Removed (MVP-5.5)",
    description="Email plus password registration was removed. Use email verification.",
)
def register() -> None:
    """Old register body is gone so two registration meanings cannot coexist."""
    raise AppError(
        code="NOT_FOUND",
        message="Not found",
        status_code=410,
    )


@router.post(
    "/auth/login",
    response_model=MeResponse,
    responses=AUTH_ERROR_RESPONSES,
    summary="Login with email and password",
    description=(
        "Compares the password hash only. Wrong email, wrong password, and "
        "an account that has no password yet all return INVALID_CREDENTIALS."
    ),
)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> MeResponse:
    _enforce_rate_limit(ip=_client_ip(request), email=str(body.email))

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

    _issue_session(response=response, user_id=user.user_id, settings=settings)
    logger.info(
        "auth_login_success",
        extra={"event": "login_success", "user_id": user.user_id},
    )
    return _me_from_user(user)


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


def _redis_unavailable(exc: Exception) -> AppError:
    return AppError(
        code="REDIS_UNAVAILABLE",
        message="Session store unavailable",
        status_code=503,
    )


def _invalid_code() -> AppError:
    return AppError(
        code="INVALID_CREDENTIALS",
        message="Invalid email or verification code",
        status_code=401,
    )


def _invalid_reset_link() -> AppError:
    return AppError(
        code="VALIDATION_ERROR",
        message=(
            "This reset link is invalid or expired. "
            "Sign in, then request a new link from your profile."
        ),
        status_code=400,
    )


@router.post(
    "/auth/email-codes",
    response_model=SentResponse,
    status_code=202,
    responses=AUTH_ERROR_RESPONSES,
    summary="Send an email verification code",
    description=(
        "Same success body whether or not the address already has an account. "
        "A new code for the same scene immediately replaces the previous one."
    ),
)
def send_email_code(
    body: EmailCodeRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> SentResponse:
    _enforce_rate_limit(ip=_client_ip(request), email=str(body.email))
    email = normalize_email(str(body.email))
    code = new_email_code()
    try:
        get_credential_store().put_email_code(
            scene=body.scene,
            email=email,
            code=code,
            ttl=EMAIL_CODE_TTL_SECONDS,
        )
    except CredentialStoreUnavailableError as exc:
        raise _redis_unavailable(exc) from exc
    get_mailer(settings).send(
        MailMessage(
            to=email,
            subject="你的验证码",
            text=(
                f"验证码：{code}\n"
                f"这封信发给 {email}，约 10 分钟内有效，只能使用一次。\n"
            ),
        )
    )
    logger.info("auth_email_code_sent", extra={"event": "email_code_sent", "scene": body.scene})
    return SentResponse()


@router.post(
    "/auth/email-codes/verify",
    response_model=MeResponse,
    responses=AUTH_ERROR_RESPONSES,
    summary="Verify an email code",
    description=(
        "Login scene enters the existing account or creates an unfinished one. "
        "Register scene creates an unfinished account, or returns "
        "EMAIL_ALREADY_REGISTERED without a session when the address is taken."
    ),
)
def verify_email_code(
    body: EmailCodeVerifyRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> MeResponse:
    _enforce_rate_limit(ip=_client_ip(request), email=str(body.email))
    email = normalize_email(str(body.email))
    try:
        matched = get_credential_store().take_email_code(
            scene=body.scene,
            email=email,
            code=body.code.strip(),
        )
    except CredentialStoreUnavailableError as exc:
        raise _redis_unavailable(exc) from exc
    if not matched:
        logger.info("auth_email_code_rejected", extra={"event": "email_code_rejected"})
        raise _invalid_code()

    users = get_user_store()
    user = users.get_by_email(email)
    if body.scene == "register" and user is not None:
        logger.info("auth_email_already_registered", extra={"event": "email_already_registered"})
        raise AppError(
            code="EMAIL_ALREADY_REGISTERED",
            message="This email is already registered. Please sign in.",
            status_code=409,
        )
    if user is None:
        try:
            user = users.create(
                new_user_id(),
                email=email,
                password_hash=None,
                display_name=None,
                mark_setup_complete=False,
            )
        except EmailAlreadyRegisteredError:
            user = users.get_by_email(email)
            if user is None or body.scene == "register":
                raise AppError(
                    code="EMAIL_ALREADY_REGISTERED",
                    message="This email is already registered. Please sign in.",
                    status_code=409,
                ) from None
    if user.status != USER_STATUS_ACTIVE:
        raise AppError(
            code="ACCOUNT_DISABLED",
            message="Account is disabled",
            status_code=403,
        )
    _issue_session(response=response, user_id=user.user_id, settings=settings)
    logger.info(
        "auth_email_code_verified",
        extra={"event": "email_code_verified", "user_id": user.user_id, "scene": body.scene},
    )
    return _me_from_user(user)


@router.get(
    "/auth/password-resets/preview",
    response_model=ResetPreviewResponse,
    responses=AUTH_ERROR_RESPONSES,
    summary="Check whether a reset link is still valid",
    description="Does not sign in, change a password, or consume the link.",
)
def preview_password_reset(
    token: str = Query(min_length=1, max_length=512),
) -> ResetPreviewResponse:
    try:
        user_id = get_credential_store().preview_reset(token)
    except CredentialStoreUnavailableError as exc:
        raise _redis_unavailable(exc) from exc
    return ResetPreviewResponse(valid=user_id is not None)


@router.post(
    "/auth/password-resets",
    response_model=PasswordUpdatedResponse,
    responses=AUTH_ERROR_RESPONSES,
    summary="Set a new password from a reset link",
    description=(
        "Changes only the account that was emailed. Revokes that account's "
        "sessions, including this browser, and does not issue a new session."
    ),
)
async def submit_password_reset(
    body: PasswordResetSubmitRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> PasswordUpdatedResponse:
    _enforce_rate_limit(ip=_client_ip(request), email="reset")
    passwords_match(body.password, body.password_confirm)
    validate_setup_password(body.password)
    try:
        user_id = get_credential_store().preview_reset(body.token)
    except CredentialStoreUnavailableError as exc:
        raise _redis_unavailable(exc) from exc
    if user_id is None:
        raise _invalid_reset_link()
    users = get_user_store()
    user = users.get(user_id)
    if user is None or user.status != USER_STATUS_ACTIVE:
        raise _invalid_reset_link()
    if user.password_hash and verify_password(user.password_hash, body.password):
        raise AppError(
            code="VALIDATION_ERROR",
            message="New password must be different from the current password",
            status_code=400,
            details={"field": "password"},
        )
    try:
        consumed = get_credential_store().take_reset(body.token)
    except CredentialStoreUnavailableError as exc:
        raise _redis_unavailable(exc) from exc
    if consumed != user_id:
        raise _invalid_reset_link()
    from app.core.password import hash_password

    updated = users.update_password_hash(user_id, hash_password(body.password))
    if updated is None:
        raise _invalid_reset_link()
    principal = await get_current_principal(request, settings)
    session_store = get_session_store()
    revoke_for_user = getattr(session_store, "revoke_for_user", None)
    try:
        if callable(revoke_for_user):
            revoke_for_user(user_id)
        if (
            principal is not None
            and principal.user_id != user_id
        ):
            session_store.revoke(principal.session_id)
    except SessionStoreUnavailableError as exc:
        raise _redis_unavailable(exc) from exc
    clear_session_cookies(response, settings=settings)
    logger.info(
        "auth_password_reset",
        extra={"event": "password_reset", "user_id": user_id},
    )
    return PasswordUpdatedResponse()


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
