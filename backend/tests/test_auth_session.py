"""T1.1 / MVP-5.1 session auth: register/login → /me → logout → CSRF."""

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
from app.core.users import get_user_store, reset_user_store_for_tests
from app.main import create_app
from tests.helpers.auth import login_as


@pytest.fixture()
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    os.environ.setdefault("APP_ENV", "development")
    os.environ["PERSISTENCE_STRICT"] = "false"
    os.environ.pop("REDIS_URL", None)
    os.environ.pop("DATABASE_URL", None)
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
    response = client.get("/api/v2/me")
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "UNAUTHENTICATED"


def test_disabled_account_cannot_use_existing_session(client: TestClient) -> None:
    csrf = login_as(client, user_id="usr_disabled_session")
    assert client.get("/api/v2/me").status_code == 200
    get_user_store().anonymize("usr_disabled_session")
    assert client.get("/api/v2/me").status_code == 401
    blocked = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": "disabled-session"},
        json={"raw_text": "should not persist"},
    )
    assert blocked.status_code == 401


def test_register_login_me_logout_flow(client: TestClient) -> None:
    """Old register is gone. Password login still uses the session cookie."""
    from app.core.password import hash_password
    from app.core.users import get_user_store

    get_user_store().upsert(
        "usr_alice",
        display_name="Alice",
        email="alice@example.com",
        password_hash=hash_password("password123"),
    )
    removed = client.post(
        "/api/v2/auth/register",
        json={
            "email": "alice@example.com",
            "password": "password123",
            "display_name": "Alice",
        },
    )
    assert removed.status_code == 410
    assert removed.json()["error"]["code"] == "NOT_FOUND"

    login = client.post(
        "/api/v2/auth/login",
        json={"email": "alice@example.com", "password": "password123"},
    )
    assert login.status_code == 200
    assert login.json()["email"] == "alice@example.com"
    assert login.json()["setup_complete"] is True
    settings = get_settings()
    assert client.cookies.get(settings.session_cookie_name)
    assert client.cookies.get(settings.csrf_cookie_name)

    me = client.get("/api/v2/me")
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    csrf = _csrf_from_cookies(client)
    logout = client.post(
        "/api/v2/auth/logout",
        headers={CSRF_HEADER: csrf},
    )
    assert logout.status_code == 204

    me_after = client.get("/api/v2/me")
    assert me_after.status_code == 401

    again = client.post(
        "/api/v2/auth/login",
        json={"email": "alice@example.com", "password": "password123"},
    )
    assert again.status_code == 200
    assert client.get("/api/v2/me").status_code == 200


def test_login_invalid_credentials(client: TestClient) -> None:
    from app.core.password import hash_password
    from app.core.users import get_user_store

    get_user_store().upsert(
        "usr_bob",
        email="bob@example.com",
        password_hash=hash_password("password123"),
    )
    get_user_store().create(
        "usr_nopass",
        email="nopass@example.com",
        password_hash=None,
        display_name=None,
        mark_setup_complete=False,
    )

    bad = client.post(
        "/api/v2/auth/login",
        json={"email": "bob@example.com", "password": "wrong-password"},
    )
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "INVALID_CREDENTIALS"

    missing = client.post(
        "/api/v2/auth/login",
        json={"email": "nobody@example.com", "password": "password123"},
    )
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "INVALID_CREDENTIALS"

    unset = client.post(
        "/api/v2/auth/login",
        json={"email": "nopass@example.com", "password": "password123"},
    )
    assert unset.status_code == 401
    assert unset.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert unset.json()["error"]["message"] == bad.json()["error"]["message"]


def test_register_duplicate_email(client: TestClient) -> None:
    response = client.post(
        "/api/v2/auth/register",
        json={"email": "dup@example.com", "password": "password123"},
    )
    assert response.status_code == 410
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_register_short_password(client: TestClient) -> None:
    response = client.post(
        "/api/v2/auth/register",
        json={"email": "short@example.com", "password": "short"},
    )
    assert response.status_code == 410
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_logout_without_csrf_returns_403(client: TestClient) -> None:
    login_as(client, user_id="usr_csrf")
    response = client.post("/api/v2/auth/logout")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_logout_with_bad_csrf_returns_403(client: TestClient) -> None:
    login_as(client, user_id="usr_csrf_bad")
    response = client.post(
        "/api/v2/auth/logout",
        headers={CSRF_HEADER: "not-the-real-token"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_fixture_login_sets_session(client: TestClient) -> None:
    login_as(
        client,
        user_id="usr_fixture",
        display_name="Fixture",
        email="fixture@example.com",
    )
    me = client.get("/api/v2/me")
    assert me.status_code == 200
    assert me.json()["user_id"] == "usr_fixture"
    assert me.json()["display_name"] == "Fixture"


def test_profile_empty_when_authenticated(client: TestClient) -> None:
    login_as(client, user_id="usr_profile")
    response = client.get("/api/v2/me/profile")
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


def test_dev_login_gone_in_all_envs(client: TestClient) -> None:
    response = client.post(
        "/api/v2/auth/dev/login",
        json={"user_id": "usr_should_410"},
    )
    assert response.status_code == 410
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_query_token_does_not_authenticate(client: TestClient) -> None:
    response = client.get(
        "/api/v2/me",
        params={"access_token": "forged", "token": "forged"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_login_rate_limited(client: TestClient) -> None:
    reset_login_rate_limiter_for_tests(limit=3, window_seconds=60.0)
    for i in range(3):
        ok = client.post(
            "/api/v2/auth/login",
            json={"email": f"rl{i}@example.com", "password": "password123"},
        )
        # Invalid credentials still count toward limit.
        assert ok.status_code == 401
    blocked = client.post(
        "/api/v2/auth/login",
        json={"email": "rlx@example.com", "password": "password123"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
