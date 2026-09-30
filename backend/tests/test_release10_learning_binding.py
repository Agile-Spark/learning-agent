"""A confirmed personal plan is the source of classroom version and node."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CSRF_HEADER
from app.core.goals import reset_goal_store_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import reset_user_store_for_tests
from app.main import create_app
from app.workers.handlers.goal_conversation import drain_goal_conversation_runs
from tests.helpers.auth import login_as


@pytest.fixture()
def client() -> Iterator[TestClient]:
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_goal_store_for_tests()
    with TestClient(create_app()) as test_client:
        yield test_client


def test_confirmed_plan_pins_classroom_version_and_current_node(client: TestClient) -> None:
    csrf = login_as(client, user_id="usr_learning_binding")
    created = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={"raw_text": "学习 Python"},
    )
    assert created.status_code == 201, created.text
    goal_id = created.json()["id"]
    assert drain_goal_conversation_runs() == 1
    generated = client.post(
        f"/api/v2/goals/{goal_id}/syllabus/generate",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={},
    )
    assert generated.status_code == 202, generated.text
    assert drain_goal_conversation_runs() == 1
    session = client.get(f"/api/v2/goals/{goal_id}/creation-session").json()
    draft = session["draft"]
    assert draft is not None
    node = draft["nodes"][0]
    confirmed = client.post(
        f"/api/v2/goals/{goal_id}/syllabus/confirm",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={"expected_version": draft["version"]},
    )
    assert confirmed.status_code == 200, confirmed.text
    version = confirmed.json()["course_version_id"]
    assert version == f"personal:{goal_id}:{draft['version']}"

    goal = client.get(f"/api/v2/goals/{goal_id}")
    assert goal.status_code == 200, goal.text
    assert goal.json()["learning_progress"] == {
        "current_node_id": node["node_id"],
        "current_node_title": node["title"],
        "phase": "TEACHING",
        "completed_count": 0,
        "total_count": len(draft["nodes"]),
        "projection": "path_index_v1",
    }

    wrong_version = client.post(
        "/api/v2/classroom/threads",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={"goal_id": goal_id, "curriculum_version": "unconfirmed"},
    )
    assert wrong_version.status_code == 422

    created_thread = client.post(
        "/api/v2/classroom/threads",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={"goal_id": goal_id, "curriculum_version": version},
    )
    assert created_thread.status_code == 201, created_thread.text
    assert created_thread.json()["curriculum_version"] == version

    other_csrf = login_as(client, user_id="usr_learning_other")
    hidden = client.post(
        "/api/v2/classroom/threads",
        headers={CSRF_HEADER: other_csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={"goal_id": goal_id, "curriculum_version": version},
    )
    assert hidden.status_code == 404
