"""Test-only auth helpers. Never expose these over HTTP."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.auth import create_session, set_session_cookies
from app.core.config import Settings, get_settings
from app.core.password import hash_password
from app.core.users import get_user_store


def login_as(
    client: TestClient,
    *,
    user_id: str = "usr_test",
    display_name: str | None = "Test User",
    email: str | None = None,
    password: str = "password123",
    settings: Settings | None = None,
) -> str:
    """Create a user + session cookie without calling any auth HTTP route.

    Returns the CSRF token for subsequent mutating requests.
    """
    cfg = settings or get_settings()
    resolved_email = email or f"{user_id}@example.com"
    store = get_user_store()
    store.upsert(
        user_id,
        display_name=display_name,
        email=resolved_email,
        password_hash=hash_password(password),
    )
    session = create_session(user_id=user_id, settings=cfg)
    # Apply cookies via a throwaway response pattern: set on TestClient cookies.
    # Starlette TestClient accepts jar updates through a dummy request cycle.
    from starlette.responses import Response

    response = Response()
    set_session_cookies(response, session=session, settings=cfg)
    # Extract Set-Cookie headers into the test client jar.
    for header_value in response.headers.getlist("set-cookie"):
        # Format: name=value; Path=/; ...
        pair = header_value.split(";", 1)[0]
        if "=" not in pair:
            continue
        name, value = pair.split("=", 1)
        client.cookies.set(name.strip(), value.strip())
    csrf = client.cookies.get(cfg.csrf_cookie_name)
    assert csrf, "expected CSRF cookie after fixture login"
    return csrf
