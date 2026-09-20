"""T1.2 profile role gate + chat API."""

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
from tests.helpers.auth import login_as
from tests.helpers.sse import assert_deltas_before_done, response_data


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


def _login(client: TestClient, user_id: str = "usr_profile_t12") -> str:
    return login_as(client, user_id=user_id)


def test_profile_unauthenticated_returns_401(client: TestClient) -> None:
    response = client.get("/api/v1/me/profile")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_empty_profile_then_role_gate_chat_and_get(
    client: TestClient,
) -> None:
    csrf = _login(client)

    empty = client.get("/api/v1/me/profile")
    assert empty.status_code == 200
    body = empty.json()
    assert body["user_id"] == "usr_profile_t12"
    assert body["role"] is None
    assert body["profile_version"] == 0

    denied = client.post(
        "/api/v1/me/profile/chat/turns",
        headers={CSRF_HEADER: csrf},
        json={"message": "hello without role"},
    )
    assert denied.status_code == 422
    assert denied.json()["error"]["code"] == "ROLE_REQUIRED"

    regen_denied = client.post(
        "/api/v1/me/profile/regenerate",
        headers={CSRF_HEADER: csrf},
    )
    assert regen_denied.status_code == 422
    assert regen_denied.json()["error"]["code"] == "ROLE_REQUIRED"

    set_role = client.put(
        "/api/v1/me/profile/role",
        headers={CSRF_HEADER: csrf},
        json={"preset": "backend_developer"},
    )
    assert set_role.status_code == 200
    role_body = set_role.json()
    assert role_body["role"] == "backend_developer"
    assert role_body["profile_version"] == 1

    chat = client.post(
        "/api/v1/me/profile/chat/turns",
        headers={CSRF_HEADER: csrf},
        json={"message": "I use Python and FastAPI daily."},
    )
    assert chat.status_code == 200
    assert_deltas_before_done(chat)
    chat_body = response_data(chat)
    assert chat_body["user_message"] == "I use Python and FastAPI daily."
    assert "assistant_message" in chat_body
    assert chat_body["assistant_message"]
    assert chat_body["profile"]["role"] == "backend_developer"
    assert chat_body["profile"]["profile_version"] >= 2
    assert chat_body["model"]["model_policy_ref"] == "profile_chat_v0_fake"
    assert chat_body["usage"]["budget_role"] == "profile_chat"
    stacks = chat_body["profile"]["tech_basics"].get("mentioned_stacks")
    assert isinstance(stacks, list)
    assert "python" in stacks
    assert "fastapi" in stacks

    got = client.get("/api/v1/me/profile")
    assert got.status_code == 200
    assert got.json()["role"] == "backend_developer"
    assert got.json()["profile_version"] >= 2


def test_custom_role_requires_label(client: TestClient) -> None:
    csrf = _login(client, user_id="usr_custom_role")
    missing = client.put(
        "/api/v1/me/profile/role",
        headers={CSRF_HEADER: csrf},
        json={"preset": "custom"},
    )
    assert missing.status_code == 400
    assert missing.json()["error"]["code"] == "VALIDATION_ERROR"

    ok = client.put(
        "/api/v1/me/profile/role",
        headers={CSRF_HEADER: csrf},
        json={"preset": "custom", "custom_label": "Mobile Engineer"},
    )
    assert ok.status_code == 200
    assert ok.json()["role"] == "custom"
    assert ok.json()["profile_json"]["custom_label"] == "Mobile Engineer"


def test_regenerate_with_role(client: TestClient) -> None:
    csrf = _login(client, user_id="usr_regen")
    client.put(
        "/api/v1/me/profile/role",
        headers={CSRF_HEADER: csrf},
        json={"preset": "frontend_developer"},
    )
    client.post(
        "/api/v1/me/profile/chat/turns",
        headers={CSRF_HEADER: csrf},
        json={"message": "React preferred"},
    )
    regen = client.post(
        "/api/v1/me/profile/regenerate",
        headers={CSRF_HEADER: csrf},
        json={"locale": "en"},
    )
    assert regen.status_code == 200
    body = response_data(regen)
    assert body["status"] == "completed"
    assert body["job_id"].startswith("job_profile_")
    assert body["profile"]["role"] == "frontend_developer"
    assert body["profile"]["profile_json"].get("summary_locale") == "en"
    summary = str(body["profile"]["profile_json"].get("summary", "")).lower()
    assert "mock regenerate" not in summary
    assert body["profile"]["role"] == "frontend_developer"


def test_mutating_profile_requires_csrf(client: TestClient) -> None:
    _login(client, user_id="usr_csrf_profile")
    response = client.put(
        "/api/v1/me/profile/role",
        json={"preset": "ai_developer"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_preset_rejects_custom_label_and_sensitive_custom(client: TestClient) -> None:
    csrf = _login(client, user_id="usr_role_rules")
    stray = client.put(
        "/api/v1/me/profile/role",
        headers={CSRF_HEADER: csrf},
        json={"preset": "ai_developer", "custom_label": "should-not"},
    )
    assert stray.status_code == 400
    assert stray.json()["error"]["code"] == "VALIDATION_ERROR"

    blocked = client.put(
        "/api/v1/me/profile/role",
        headers={CSRF_HEADER: csrf},
        json={"preset": "custom", "custom_label": "含色情测试"},
    )
    assert blocked.status_code == 400
    assert blocked.json()["error"]["code"] == "VALIDATION_ERROR"
