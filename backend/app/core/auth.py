"""Authentication dependencies: BFF session cookie → Principal (T1.1)."""

from __future__ import annotations

import secrets
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Literal

from fastapi import Depends, Request, Response
from starlette.responses import Response as StarletteResponse

from app.core.config import Settings, get_settings
from app.core.data_rights import get_data_rights_store
from app.core.errors import AppError
from app.core.session import (
    SessionRecord,
    SessionStore,
    SessionStoreUnavailableError,
    get_session_store,
)
from app.core.users import USER_STATUS_ACTIVE, UserRecord, UserRepository, get_user_store

CSRF_HEADER = "X-CSRF-Token"
SameSite = Literal["lax", "strict", "none"]


@dataclass(frozen=True, slots=True)
class Principal:
    """Authenticated subject resolved from the server-side session."""

    user_id: str
    session_id: str
    display_name: str | None = None
    email: str | None = None


def new_session_id() -> str:
    return f"ses_{secrets.token_urlsafe(24)}"


def new_user_id() -> str:
    return f"usr_{secrets.token_urlsafe(16)}"


def new_csrf_secret() -> str:
    return secrets.token_urlsafe(32)


def create_session(
    *,
    user_id: str,
    settings: Settings,
    store: SessionStore | None = None,
) -> SessionRecord:
    """Allocate a new server-side session with CSRF secret."""
    session_store = store or get_session_store()
    now = time.time()
    session = SessionRecord(
        session_id=new_session_id(),
        user_id=user_id,
        created_at=now,
        expires_at=now + settings.session_ttl_seconds,
        revoked=False,
        csrf_secret=new_csrf_secret(),
    )
    try:
        session_store.put(session)
    except SessionStoreUnavailableError:
        raise
    return session


def set_session_cookies(
    response: Response | StarletteResponse,
    *,
    session: SessionRecord,
    settings: Settings,
) -> None:
    """Attach HttpOnly session cookie + readable CSRF cookie (Double Submit)."""
    max_age = max(1, int(session.expires_at - time.time()))
    samesite: SameSite = "lax"
    response.set_cookie(
        key=settings.session_cookie_name,
        value=session.session_id,
        max_age=max_age,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite=samesite,
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=session.csrf_secret,
        max_age=max_age,
        path="/",
        secure=settings.cookie_secure,
        httponly=False,
        samesite=samesite,
    )


def clear_session_cookies(
    response: Response | StarletteResponse,
    *,
    settings: Settings,
) -> None:
    samesite: SameSite = "lax"
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite=samesite,
    )
    response.delete_cookie(
        key=settings.csrf_cookie_name,
        path="/",
        secure=settings.cookie_secure,
        httponly=False,
        samesite=samesite,
    )


def _load_principal(
    *,
    session_id: str | None,
    store: SessionStore,
    users: UserRepository,
) -> Principal | None:
    if not session_id:
        return None
    try:
        session = store.get(session_id)
    except SessionStoreUnavailableError as exc:
        raise AppError(
            code="REDIS_UNAVAILABLE",
            message="Session store unavailable",
            status_code=503,
        ) from exc
    if session is None:
        return None
    user = users.get(session.user_id)
    if user is None:
        return None
    if user.status != USER_STATUS_ACTIVE and not get_data_rights_store().is_deletion_in_progress(
        session.user_id
    ):
        return None
    return Principal(
        user_id=session.user_id,
        session_id=session.session_id,
        display_name=user.display_name,
        email=user.email,
    )


async def get_current_principal(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Principal | None:
    """Resolve principal from session cookie; None when anonymous."""
    raw = request.cookies.get(settings.session_cookie_name)
    return _load_principal(
        session_id=raw,
        store=get_session_store(),
        users=get_user_store(),
    )


async def require_user(
    principal: Principal | None = Depends(get_current_principal),
) -> AsyncIterator[Principal]:
    """Require an authenticated session or raise 401 UNAUTHENTICATED."""
    if principal is None:
        raise AppError(
            code="UNAUTHENTICATED",
            message="Authentication required",
            status_code=401,
        )
    from app.adapters.db.durable import hydrate_owner_records
    from app.adapters.db.owner_scope import owner_scope

    with owner_scope(principal.user_id):
        hydrate_owner_records(principal.user_id)
        yield principal


def ensure_owner(resource_owner_id: str, principal: Principal) -> None:
    """Object-level ownership check; cross-user → 404 (no existence leak)."""
    if resource_owner_id != principal.user_id:
        raise AppError(
            code="NOT_FOUND",
            message="Resource not found",
            status_code=404,
        )


def require_csrf(
    request: Request,
    *,
    settings: Settings | None = None,
) -> None:
    """Validate Double Submit CSRF header against CSRF cookie."""
    cfg = settings or get_settings()
    cookie_token = request.cookies.get(cfg.csrf_cookie_name)
    header_token = request.headers.get(CSRF_HEADER)
    if (
        not cookie_token
        or not header_token
        or not secrets.compare_digest(cookie_token, header_token)
    ):
        raise AppError(
            code="CSRF_FAILED",
            message="CSRF token missing or mismatch",
            status_code=403,
            details={"header": CSRF_HEADER},
        )


def user_to_me_fields(user: UserRecord) -> dict[str, str | None]:
    return {
        "user_id": user.user_id,
        "display_name": user.display_name,
        "email": user.email,
        "workspace_id": user.user_id,
    }
