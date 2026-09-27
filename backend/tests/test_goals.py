"""T2.1 goals: create/list/get/clarify, idempotency, IDOR, state machine."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CSRF_HEADER
from app.core.config import get_settings
from app.core.goal_profiles import reset_goal_profile_store_for_tests
from app.core.goals import get_goal_store, reset_goal_store_for_tests
from app.core.profiles import reset_profile_store_for_tests
from app.core.rate_limit import reset_login_rate_limiter_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import reset_user_store_for_tests
from app.domain.goal.status import GoalStatus, assert_transition, can_transition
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
    reset_goal_store_for_tests()
    reset_goal_profile_store_for_tests()
    reset_login_rate_limiter_for_tests()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_goal_store_for_tests()
    reset_goal_profile_store_for_tests()
    reset_login_rate_limiter_for_tests()


def _login(client: TestClient, user_id: str = "usr_goal_t21") -> str:
    return login_as(client, user_id=user_id)


def _idem_key() -> str:
    return str(uuid.uuid4())


def test_goals_unauthenticated_returns_401(client: TestClient) -> None:
    response = client.get("/api/v2/goals")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_create_list_get_and_idor(client: TestClient) -> None:
    csrf_a = _login(client, "usr_owner_a")
    key = _idem_key()
    created = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf_a, "Idempotency-Key": key},
        json={"raw_text": "Learn RAG with Python in 4 weeks"},
    )
    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "diagnosing"
    assert body["owner_user_id"] == "usr_owner_a"
    assert body["raw_text"] == "Learn RAG with Python in 4 weeks"
    goal_id = body["id"]
    assert goal_id.startswith("goal_")
    # tech + timeline confirmed; outcome/level may remain open (no invention).
    pf = body["parsed_fields"]
    assert "tech_topic" in pf["confirmed"] or "expected_timeline" in pf["confirmed"]
    assert isinstance(pf["ambiguities"], list)

    listed = client.get("/api/v2/goals")
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == goal_id

    got = client.get(f"/api/v2/goals/{goal_id}")
    assert got.status_code == 200
    assert got.json()["id"] == goal_id

    # Switch user — cross-user GET must 404 (no existence leak).
    client.cookies.clear()
    _login(client, "usr_owner_b")
    cross = client.get(f"/api/v2/goals/{goal_id}")
    assert cross.status_code == 404
    assert cross.json()["error"]["code"] == "NOT_FOUND"

    listed_b = client.get("/api/v2/goals")
    assert listed_b.status_code == 200
    assert listed_b.json()["items"] == []


def test_goal_profile_is_initialized_and_owner_scoped(client: TestClient) -> None:
    csrf = _login(client, "usr_profile_owner")
    created = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"raw_text": "Learn Python HTTP APIs"},
    )
    assert created.status_code == 201
    goal_id = created.json()["id"]

    profile = client.get(f"/api/v2/goals/{goal_id}/profile")
    assert profile.status_code == 200
    assert profile.json()["goal_id"] == goal_id
    assert profile.json()["payload"]["skill_prior_snapshot"]["match_stage"] == "coarse"

    client.cookies.clear()
    _login(client, "usr_profile_other")
    assert client.get(f"/api/v2/goals/{goal_id}/profile").status_code == 404


def test_create_idempotency_replay_and_conflict(client: TestClient) -> None:
    csrf = _login(client)
    key = _idem_key()
    payload = {"raw_text": "Build a FastAPI microservice"}

    first = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": key},
        json=payload,
    )
    assert first.status_code == 201
    goal_id = first.json()["id"]

    replay = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": key},
        json=payload,
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == goal_id

    conflict = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": key},
        json={"raw_text": "Completely different goal text"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

    # Still only one goal for the owner.
    listed = client.get("/api/v2/goals")
    assert len(listed.json()["items"]) == 1


def test_create_requires_idempotency_key_and_csrf(client: TestClient) -> None:
    csrf = _login(client)
    missing_key = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf},
        json={"raw_text": "Learn Kubernetes"},
    )
    assert missing_key.status_code == 400
    assert missing_key.json()["error"]["code"] == "VALIDATION_ERROR"

    client.cookies.clear()
    # Fresh login then drop CSRF header.
    _login(client, "usr_csrf_goal")
    no_csrf = client.post(
        "/api/v2/goals",
        headers={"Idempotency-Key": _idem_key()},
        json={"raw_text": "Learn Kubernetes"},
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "CSRF_FAILED"


def test_delete_goal_requires_confirmation_path_and_is_idempotent(client: TestClient) -> None:
    csrf = _login(client, "usr_delete_owner")
    created = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"raw_text": "Learn HTTP APIs"},
    )
    goal_id = created.json()["id"]
    delete_key = _idem_key()
    deleted = client.delete(
        f"/api/v2/goals/{goal_id}",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": delete_key},
    )
    assert deleted.status_code == 202
    body = deleted.json()
    assert body["status"] == "deleted"
    assert client.get("/api/v2/goals").json()["items"] == []
    assert client.get(f"/api/v2/goals/{goal_id}").status_code == 404
    assert client.get(f"/api/v2/goals/{goal_id}/profile").status_code == 404

    replay = client.delete(
        f"/api/v2/goals/{goal_id}",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": delete_key},
    )
    assert replay.status_code == 200
    assert replay.json()["request_id"] == body["request_id"]
    status = client.get(f"/api/v2/deletion-requests/{body['request_id']}")
    assert status.status_code == 200
    assert status.json()["status"] == "deleted"


def test_delete_goal_hides_cross_user_and_requires_csrf(client: TestClient) -> None:
    owner_csrf = _login(client, "usr_delete_owner_a")
    created = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: owner_csrf, "Idempotency-Key": _idem_key()},
        json={"raw_text": "Learn SQL"},
    )
    goal_id = created.json()["id"]
    client.cookies.clear()
    _login(client, "usr_delete_owner_b")
    forbidden = client.delete(
        f"/api/v2/goals/{goal_id}",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert forbidden.status_code == 403
    csrf = client.cookies.get(get_settings().csrf_cookie_name)
    cross_user = client.delete(
        f"/api/v2/goals/{goal_id}",
        headers={CSRF_HEADER: csrf or "", "Idempotency-Key": _idem_key()},
    )
    assert cross_user.status_code == 404


def test_clarify_marks_ambiguity_without_invention(client: TestClient) -> None:
    csrf = _login(client)
    created = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"raw_text": "我想学点东西"},  # intentionally vague
    )
    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "diagnosing"
    goal_id = body["id"]
    store = get_goal_store()
    seeded = store.get(goal_id)
    assert seeded is not None
    seeded.status = GoalStatus.draft
    store.put(seeded)
    got = client.get(f"/api/v2/goals/{goal_id}")
    assert got.status_code == 200
    body = got.json()
    # Vague text → no invented tech/outcome/level/timeline. Clarify is off the
    # product path; this test only covers the leftover draft route.
    assert body["parsed_fields"]["confirmed"] == {}
    assert set(body["parsed_fields"]["ambiguities"]) == {
        "tech_topic",
        "target_outcome",
        "current_level",
        "expected_timeline",
    }
    assert body["parsed_fields"]["next_question"]

    goal_id = body["id"]
    clarify = client.post(
        f"/api/v2/goals/{goal_id}/clarify",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"answers": {"tech_topic": "LangGraph"}},
    )
    assert clarify.status_code == 200
    result = clarify.json()
    assert result["goal"]["status"] == "clarifying"
    assert "tech_topic" in result["confirmed_fields"]
    assert "tech_topic" not in result["ambiguities"]
    assert "target_outcome" in result["ambiguities"]
    assert result["next_question"]
    # Unanswered fields remain open — not invented.
    confirmed = result["goal"]["parsed_fields"]["confirmed"]
    assert confirmed.get("tech_topic") == "LangGraph"
    assert "current_level" not in confirmed
    assert "expected_timeline" not in confirmed


def test_clarify_idempotent_and_state_denied_after_illegal(client: TestClient) -> None:
    csrf = _login(client)
    created = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"raw_text": "Learn Python"},
    )
    goal_id = created.json()["id"]
    seeded = get_goal_store().get(goal_id)
    assert seeded is not None
    seeded.status = GoalStatus.draft
    get_goal_store().put(seeded)
    key = _idem_key()
    payload = {"answers": {"current_level": "beginner"}, "message": None}

    first = client.post(
        f"/api/v2/goals/{goal_id}/clarify",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": key},
        json=payload,
    )
    assert first.status_code == 200

    replay = client.post(
        f"/api/v2/goals/{goal_id}/clarify",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": key},
        json=payload,
    )
    assert replay.status_code == 200
    assert replay.json()["goal"]["id"] == goal_id

    conflict = client.post(
        f"/api/v2/goals/{goal_id}/clarify",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": key},
        json={"answers": {"current_level": "advanced"}},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_clarify_cross_user_404(client: TestClient) -> None:
    csrf_a = _login(client, "usr_clarify_a")
    created = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf_a, "Idempotency-Key": _idem_key()},
        json={"raw_text": "Learn MCP"},
    )
    goal_id = created.json()["id"]

    client.cookies.clear()
    csrf_b = _login(client, "usr_clarify_b")
    denied = client.post(
        f"/api/v2/goals/{goal_id}/clarify",
        headers={CSRF_HEADER: csrf_b, "Idempotency-Key": _idem_key()},
        json={"answers": {"tech_topic": "MCP"}},
    )
    assert denied.status_code == 404
    assert denied.json()["error"]["code"] == "NOT_FOUND"


def test_clarify_denied_when_not_in_clarify_phase(client: TestClient) -> None:
    csrf = _login(client, "usr_state_denied")
    created = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"raw_text": "Learn FastAPI"},
    )
    goal_id = created.json()["id"]

    # Force a post-clarify status (simulates T2.2+ progress) via store.
    store = get_goal_store()
    goal = store.get(goal_id)
    assert goal is not None
    goal.status = GoalStatus.diagnosing
    store.put(goal)

    denied = client.post(
        f"/api/v2/goals/{goal_id}/clarify",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"answers": {"tech_topic": "FastAPI"}},
    )
    assert denied.status_code == 422
    assert denied.json()["error"]["code"] == "STATE_TRANSITION_DENIED"


def test_domain_state_machine_whitelist() -> None:
    assert can_transition(GoalStatus.draft, GoalStatus.clarifying)
    assert can_transition(GoalStatus.clarifying, GoalStatus.draft)
    assert can_transition(GoalStatus.clarifying, GoalStatus.diagnosing)
    assert not can_transition(GoalStatus.draft, GoalStatus.active)
    assert not can_transition(GoalStatus.active, GoalStatus.draft)

    assert_transition(GoalStatus.draft, GoalStatus.clarifying)
    with pytest.raises(Exception) as exc_info:
        assert_transition(GoalStatus.draft, GoalStatus.active)
    err = exc_info.value
    assert getattr(err, "code", None) == "STATE_TRANSITION_DENIED"
