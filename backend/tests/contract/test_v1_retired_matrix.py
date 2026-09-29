"""Every method in the frozen v1 contract is retired without business writes."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.goals import get_goal_store, reset_goal_store_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import reset_user_store_for_tests
from app.main import create_app
from app.modules.classroom.adapters.memory import get_memory_classroom_v2_store
from app.modules.classroom.public import reset_classroom_v2_facade
from tests.helpers.auth import login_as


@pytest.mark.parametrize("module", [
    "app.application.classroom_service",
    "app.adapters.langgraph.orchestrator",
    "app.adapters.langgraph.classroom_subgraph",
])
def test_retired_modules_are_not_importable(module: str) -> None:
    import importlib

    with pytest.raises(ModuleNotFoundError):
        importlib.import_module(module)


def test_retired_monolithic_worker_rejects_execution() -> None:
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-m", "app.workers.runner"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "retired" in result.stderr

V1_ROUTES = {
    "GET": (
        "/health/live", "/health/ready", "/auth/password-resets/preview",
        "/me", "/me/profile", "/me/points", "/me/badges", "/me/mastery",
        "/goals", "/goals/{goal_id}", "/goals/{goal_id}/diagnostic",
        "/goals/{goal_id}/plan", "/courses", "/courses/{course_version_id}",
        "/classroom/threads/{thread_id}", "/classroom/threads/{thread_id}/history",
        "/classroom/threads/{thread_id}/events", "/me/practices",
        "/practices/{practice_id}", "/practices/{practice_id}/snapshots",
        "/practices/{practice_id}/runs/{run_id}", "/goals/{goal_id}/project",
        "/me/data-requests/{request_id}",
        "/me/data-requests/{request_id}/download",
    ),
    "POST": (
        "/auth/login", "/auth/logout", "/auth/email-codes",
        "/auth/email-codes/verify", "/auth/password-resets",
        "/me/profile/chat/turns", "/me/profile/confirm",
        "/me/profile/regenerate", "/me/setup", "/me/password-reset-requests",
        "/goals", "/goals/{goal_id}/clarify",
        "/goals/{goal_id}/diagnostic/followups",
        "/goals/{goal_id}/diagnostic/answers",
        "/goals/{goal_id}/diagnostic/finish",
        "/goals/{goal_id}/plan/refine", "/goals/{goal_id}/plan/abandon",
        "/goals/{goal_id}/plan/retry", "/goals/{goal_id}/plan/confirm",
        "/goals/{goal_id}/plan/revise", "/goals/{goal_id}/classroom/thread",
        "/classroom/threads/{thread_id}/turns",
        "/classroom/threads/{thread_id}/actions/help", "/practices",
        "/practices/{practice_id}/runs",
        "/goals/{goal_id}/project/stages/{stage_id}/submit",
        "/me/export", "/me/deletion",
    ),
    "PUT": (
        "/me/profile/role", "/goals/{goal_id}/plan",
        "/practices/{practice_id}/code",
    ),
}


@pytest.fixture()
def client() -> Iterator[TestClient]:
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_goal_store_for_tests()
    reset_classroom_v2_facade()
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.mark.parametrize(
    ("method", "path"),
    [(method, path) for method, paths in V1_ROUTES.items() for path in paths],
)
def test_v1_method_is_gone_for_anonymous_and_signed_in(
    client: TestClient, method: str, path: str
) -> None:
    url = "/api/v1" + path.format(
        goal_id="retired",
        course_version_id="retired",
        thread_id="retired",
        practice_id="retired",
        run_id="retired",
        stage_id="retired",
        request_id="retired",
    )
    anonymous = client.request(method, url, follow_redirects=False)
    assert anonymous.status_code == 404
    csrf = login_as(client, user_id="usr_retired")
    signed_in = client.request(
        method,
        url,
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "retired-key"},
        follow_redirects=False,
    )
    assert signed_in.status_code == 404
    assert get_goal_store().list_for_owner("usr_retired") == []
    assert get_memory_classroom_v2_store().begin().find_thread_by_goal(
        owner_user_id="usr_retired", goal_id="retired"
    ) is None
