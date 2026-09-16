"""T1.1 session auth: login → /me → logout → CSRF → env gating."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CSRF_HEADER
from app.core.config import get_settings
from app.core.profiles import reset_profile_store_for_tests
from app.core.rate_limit import reset_login_rate_limiter_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import reset_user_store_for_tests
from app.main import create_app


@pytest.fixture()
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    os.environ.setdefault("APP_ENV", "development")
    # Avoid Redis coupling in unit tests.
    os.environ.pop("REDIS_URL", None)
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_login_rate_limiter_for_tests()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_login_rate_limiter_for_tests()


def _csrf_from_cookies(client: TestClient) -> str:
    settings = get_settings()
    token = client.cookies.get(settings.csrf_cookie_name)
    assert token, "expected CSRF cookie after login"
    return token


def test_me_unauthenticated_returns_401(client: TestClient) -> None:
    response = client.get("/api/v1/me")
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "UNAUTHENTICATED"


def test_login_me_logout_flow(client: TestClient) -> None:
    login = client.post(
        "/api/v1/auth/dev/login",
        json={
            "user_id": "usr_test_alice",
            "display_name": "Alice",
            "email": "alice@example.com",
        },
    )
    assert login.status_code == 200
    payload = login.json()
    assert payload["user_id"] == "usr_test_alice"
    assert payload["workspace_id"] == "usr_test_alice"
    assert payload["display_name"] == "Alice"
    settings = get_settings()
    assert client.cookies.get(settings.session_cookie_name)
    assert client.cookies.get(settings.csrf_cookie_name)

    me = client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["user_id"] == "usr_test_alice"

    points = client.get("/api/v1/me/points")
    assert points.status_code == 200
    assert points.json() == {"earned": 0, "remaining": 0, "currency": "points"}

    csrf = _csrf_from_cookies(client)
    logout = client.post(
        "/api/v1/auth/logout",
        headers={CSRF_HEADER: csrf},
    )
    assert logout.status_code == 204

    me_after = client.get("/api/v1/me")
    assert me_after.status_code == 401
    assert me_after.json()["error"]["code"] == "UNAUTHENTICATED"


def test_logout_without_csrf_returns_403(client: TestClient) -> None:
    login = client.post(
        "/api/v1/auth/dev/login",
        json={"user_id": "usr_csrf"},
    )
    assert login.status_code == 200

    response = client.post("/api/v1/auth/logout")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_logout_with_bad_csrf_returns_403(client: TestClient) -> None:
    login = client.post(
        "/api/v1/auth/dev/login",
        json={"user_id": "usr_csrf_bad"},
    )
    assert login.status_code == 200

    response = client.post(
        "/api/v1/auth/logout",
        headers={CSRF_HEADER: "not-the-real-token"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_dev_login_generates_user_id_when_omitted(client: TestClient) -> None:
    response = client.post("/api/v1/auth/dev/login", json={})
    assert response.status_code == 200
    user_id = response.json()["user_id"]
    assert user_id.startswith("usr_")


def test_profile_empty_when_authenticated(client: TestClient) -> None:
    client.post(
        "/api/v1/auth/dev/login",
        json={"user_id": "usr_profile"},
    )
    response = client.get("/api/v1/me/profile")
    assert response.status_code == 200
    body = response.json()
    assert body["user_id"] == "usr_profile"
    assert body["role"] is None
    assert body["profile_version"] == 0


def test_ensure_owner_hides_cross_user(client: TestClient) -> None:
    from app.core.auth import Principal, ensure_owner
    from app.core.errors import AppError

    principal = Principal(user_id="usr_a", session_id="ses_x")
    with pytest.raises(AppError) as exc_info:
        ensure_owner("usr_b", principal)
    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "NOT_FOUND"


def test_production_env_has_no_dev_login(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("AUTH_DEV_LOGIN_ENABLED", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    app = create_app()
    with TestClient(app) as prod_client:
        response = prod_client.post(
            "/api/v1/auth/dev/login",
            json={"user_id": "usr_should_404"},
        )
        assert response.status_code == 404
        # Logout still exists but requires session + CSRF.
        logout = prod_client.post("/api/v1/auth/logout")
        assert logout.status_code == 403
        assert logout.json()["error"]["code"] == "CSRF_FAILED"
    get_settings.cache_clear()


def test_production_fail_fast_when_dev_login_forced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Misconfig AUTH_DEV_LOGIN_ENABLED=true under production must refuse start."""
    from pydantic import ValidationError

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("AUTH_DEV_LOGIN_ENABLED", "true")
    get_settings.cache_clear()
    with pytest.raises(ValidationError):
        get_settings()
    get_settings.cache_clear()


def test_query_token_does_not_authenticate(client: TestClient) -> None:
    """鉴权只认 session cookie；query token 不得成为主体。"""
    response = client.get(
        "/api/v1/me",
        params={"access_token": "forged", "token": "forged"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_login_rate_limited(client: TestClient) -> None:
    reset_login_rate_limiter_for_tests(limit=3, window_seconds=60.0)
    for _ in range(3):
        ok = client.post(
            "/api/v1/auth/dev/login",
            json={"user_id": "usr_rl"},
        )
        assert ok.status_code == 200
    blocked = client.post(
        "/api/v1/auth/dev/login",
        json={"user_id": "usr_rl"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
