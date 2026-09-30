"""T1 route mapping and security equivalence during the v1/v2 cutover."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.auth import create_session
from app.core.config import get_settings
from app.core.goals import get_goal_store
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import get_user_store, reset_user_store_for_tests
from app.main import create_app
from tests.helpers.auth import login_as
from tests.helpers.learning import seed_confirmed_goal


@pytest.fixture()
def client() -> Iterator[TestClient]:
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    with TestClient(create_app()) as test_client:
        yield test_client
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()


def test_v2_openapi_has_native_business_contracts_only(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert all(not path.startswith("/api/v1/") for path in paths)
    assert "/api/v2/goals" in paths
    assert "/api/v2/practices" in paths
    assert "/api/v2/me/data-rights/export" in paths
    assert "/api/v2/me/data-rights/requests/{request_id}" in paths
    assert "/api/v2/goals/{goal_id}/classroom/thread" not in paths


def test_v2_learning_setup_gate_and_auth_preserved(client: TestClient) -> None:
    user_id = "usr_t1_incomplete"
    get_user_store().create(
        user_id,
        email="t1-incomplete@example.com",
        password_hash=None,
        display_name=None,
        mark_setup_complete=False,
    )
    session = create_session(user_id=user_id, settings=get_settings())
    client.cookies.set(get_settings().session_cookie_name, session.session_id)
    client.cookies.set(get_settings().csrf_cookie_name, session.csrf_secret)

    for path in ("/api/v2/goals", "/api/v2/practices"):
        response = client.get(path)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "SETUP_REQUIRED"

    response = client.get("/api/v2/me")
    assert response.status_code == 200
    assert response.json()["setup_complete"] is False


def test_v2_mutation_requires_csrf_and_auth(client: TestClient) -> None:
    unauthenticated = client.get("/api/v2/me/profile")
    assert unauthenticated.status_code == 401
    assert unauthenticated.json()["error"]["code"] == "UNAUTHENTICATED"

    blocked = client.post("/api/v2/goals", json={})
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "CSRF_FAILED"


def test_v1_rest_and_sse_are_unreachable_without_writes(client: TestClient) -> None:
    user_id = "usr_cutover_negative"
    get_user_store().create(
        user_id,
        email="cutover-negative@example.com",
        password_hash="test-hash",
        mark_setup_complete=True,
    )
    session = create_session(user_id=user_id, settings=get_settings())
    client.cookies.set(get_settings().session_cookie_name, session.session_id)
    client.cookies.set(get_settings().csrf_cookie_name, session.csrf_secret)
    headers = {"X-CSRF-Token": session.csrf_secret, "Idempotency-Key": "cutover-test"}

    assert client.post(
        "/api/v1/goals", headers=headers, json={"raw_text": "old path"}
    ).status_code == 404
    assert client.post(
        "/api/v1/classroom/threads/old/turns",
        headers=headers,
        json={"message": "old path"},
    ).status_code == 404
    assert client.get("/api/v1/classroom/threads/old/events").status_code == 404
    assert client.get("/api/v1/me/data-requests/old").status_code == 404
    assert get_goal_store().list_for_owner(user_id) == []


def test_v2_classroom_snapshot_and_sse_hide_other_owner(client: TestClient) -> None:
    owner_csrf = login_as(client, user_id="usr_classroom_owner")
    version = "personal:goal_contract:1"
    seed_confirmed_goal(
        goal_id="goal_contract", owner_user_id="usr_classroom_owner", version=version
    )
    thread_id = f"cth_contract_{uuid.uuid4().hex}"
    created = client.post(
        "/api/v2/classroom/threads",
        headers={"X-CSRF-Token": owner_csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "goal_id": "goal_contract",
            "curriculum_version": version,
            "thread_id": thread_id,
        },
    )
    assert created.status_code == 201

    login_as(client, user_id="usr_classroom_other")
    snapshot = client.get(f"/api/v2/classroom/threads/{thread_id}/snapshot")
    events = client.get(f"/api/v2/classroom/threads/{thread_id}/events")
    assert snapshot.status_code == 404
    assert events.status_code == 404
