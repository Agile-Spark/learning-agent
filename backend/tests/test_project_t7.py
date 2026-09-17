"""T7.1 project stages + T7.2 badge projection."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.application.badge_service import reset_badge_service_for_tests
from app.application.project_service import reset_project_service_for_tests
from app.core.auth import CSRF_HEADER
from app.core.badges import get_badge_store, reset_badge_store_for_tests
from app.core.config import get_settings
from app.core.goals import get_goal_store, reset_goal_store_for_tests
from app.core.profiles import reset_profile_store_for_tests
from app.core.project import get_project_store, reset_project_store_for_tests
from app.core.rate_limit import reset_login_rate_limiter_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import reset_user_store_for_tests
from app.domain.badge.models import (
    BADGE_COURSE_C1,
    BADGE_STAGE_ACCEPTANCE,
    BADGE_STAGE_DRAFT,
    assert_badge_catalog_copy_safe,
)
from app.domain.goal.status import GoalStatus
from app.domain.plan.catalog_v0_mock import DEFAULT_COURSE_VERSION_ID
from app.domain.project.models import (
    EVENT_BADGE_AWARDED,
    EVENT_PROJECT_STAGE_COMPLETED,
    FORBIDDEN_BADGE_COPY,
    PROJECT_COMPLETED,
    STATUS_AVAILABLE,
    STATUS_LOCKED,
    STATUS_PASSED,
)
from app.main import create_app


@pytest.fixture()
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    os.environ.setdefault("APP_ENV", "development")
    os.environ.pop("REDIS_URL", None)
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_goal_store_for_tests()
    reset_project_store_for_tests()
    reset_badge_store_for_tests()
    reset_project_service_for_tests()
    reset_badge_service_for_tests()
    reset_login_rate_limiter_for_tests()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_goal_store_for_tests()
    reset_project_store_for_tests()
    reset_badge_store_for_tests()
    reset_project_service_for_tests()
    reset_badge_service_for_tests()
    reset_login_rate_limiter_for_tests()


def _login(client: TestClient, user_id: str = "usr_t7") -> str:
    resp = client.post(
        "/api/v1/auth/dev/login",
        json={"user_id": user_id, "display_name": "T7"},
    )
    assert resp.status_code == 200
    settings = get_settings()
    csrf = client.cookies.get(settings.csrf_cookie_name)
    assert csrf
    return csrf


def _idem_key() -> str:
    return str(uuid.uuid4())


def _seed_active_goal(
    client: TestClient,
    csrf: str,
    *,
    course_version_id: str = DEFAULT_COURSE_VERSION_ID,
) -> str:
    created = client.post(
        "/api/v1/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"raw_text": "Learn LLM and ship a tech Q&A assistant"},
    )
    assert created.status_code == 201
    goal_id = str(created.json()["id"])

    store = get_goal_store()
    goal = store.get(goal_id)
    assert goal is not None
    goal.status = GoalStatus.active
    goal.course_version_id = course_version_id
    goal.apply_plan_json(
        {
            "catalog_ref": "course_catalog_v0_mock",
            "course_version_id": course_version_id,
            "path_node_ids": ["sk_c1_01_api_call"],
        }
    )
    store.put(goal)
    return goal_id


def test_badge_catalog_forbids_mastery_skip_copy() -> None:
    assert_badge_catalog_copy_safe()
    from app.domain.badge.models import BADGE_CATALOG

    blob = "\n".join(
        f"{e.title}\n{e.description}\n{e.unlock_hint}" for e in BADGE_CATALOG
    )
    for forbidden in FORBIDDEN_BADGE_COPY:
        assert forbidden not in blob


def test_get_project_requires_auth(client: TestClient) -> None:
    resp = client.get("/api/v1/goals/goal_x/project")
    assert resp.status_code == 401


def test_get_project_goal_not_confirmed(client: TestClient) -> None:
    csrf = _login(client)
    created = client.post(
        "/api/v1/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"raw_text": "draft only"},
    )
    goal_id = created.json()["id"]
    resp = client.get(f"/api/v1/goals/{goal_id}/project")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "GOAL_NOT_CONFIRMED"


def test_get_project_cross_user_404(client: TestClient) -> None:
    csrf_a = _login(client, "usr_t7_a")
    goal_id = _seed_active_goal(client, csrf_a)

    client.post("/api/v1/auth/logout", headers={CSRF_HEADER: csrf_a})
    _login(client, "usr_t7_b")
    resp = client.get(f"/api/v1/goals/{goal_id}/project")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_full_project_delivery_awards_badges(client: TestClient) -> None:
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)

    proj = client.get(f"/api/v1/goals/{goal_id}/project")
    assert proj.status_code == 200
    body = proj.json()
    assert body["theme"] == "C1"
    assert body["course_version_id"] == DEFAULT_COURSE_VERSION_ID
    assert "技术问答助手" in body["completion_project"]
    assert body["progress"]["stages_total"] == 2
    assert body["progress"]["stages_completed"] == 0
    stages = body["stages"]
    assert stages[0]["status"] == STATUS_AVAILABLE
    assert stages[1]["status"] == STATUS_LOCKED
    draft_id = stages[0]["id"]
    accept_id = stages[1]["id"]

    # Locked stage cannot submit.
    locked = client.post(
        f"/api/v1/goals/{goal_id}/project/stages/{accept_id}/submit",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={
            "artifact_refs": ["placeholder://demo"],
            "checklist": {
                "meets_rubric": True,
                "explainable": True,
                "demo_ready": True,
            },
            "summary": "x" * 25,
        },
    )
    assert locked.status_code == 422
    assert locked.json()["error"]["code"] == "STATE_TRANSITION_DENIED"

    # Incomplete draft checklist → 400.
    bad = client.post(
        f"/api/v1/goals/{goal_id}/project/stages/{draft_id}/submit",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"artifact_refs": ["placeholder://a"], "checklist": {}},
    )
    assert bad.status_code == 400
    assert "checklist_incomplete" in bad.json()["error"]["details"]["reason_codes"]

    # Pass draft.
    draft_ok = client.post(
        f"/api/v1/goals/{goal_id}/project/stages/{draft_id}/submit",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={
            "artifact_refs": ["placeholder://repo/README.md"],
            "checklist": {"has_artifact_link": True, "self_checked": True},
            "use_fake_judge": True,
        },
    )
    assert draft_ok.status_code == 200
    dbody = draft_ok.json()
    assert dbody["stages"][0]["status"] == STATUS_PASSED
    assert dbody["stages"][1]["status"] == STATUS_AVAILABLE
    assert dbody["acceptance"]["passed"] is True
    assert dbody["acceptance"]["fake_judge_used"] is True
    assert any(b["badge_code"] == BADGE_STAGE_DRAFT for b in dbody["badges_awarded"])
    assert dbody["events"]["project_stage_completed_id"]
    assert dbody["status"] != PROJECT_COMPLETED

    # Pass acceptance → project completed + course badge.
    accept_ok = client.post(
        f"/api/v1/goals/{goal_id}/project/stages/{accept_id}/submit",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={
            "artifact_refs": ["placeholder://repo/demo"],
            "checklist": {
                "meets_rubric": True,
                "explainable": True,
                "demo_ready": True,
            },
            "summary": "交付可运行技术问答助手并附最小评测说明。",
        },
    )
    assert accept_ok.status_code == 200
    abody = accept_ok.json()
    assert abody["status"] == PROJECT_COMPLETED
    assert abody["progress"]["percent"] == 100
    codes = {b["badge_code"] for b in abody["badges_awarded"]}
    assert BADGE_STAGE_ACCEPTANCE in codes
    assert BADGE_COURSE_C1 in codes

    # Event order: stage completed before badge awarded.
    published = get_project_store().list_published_outbox()
    types = [e.event_type for e in published]
    assert EVENT_PROJECT_STAGE_COMPLETED in types
    assert EVENT_BADGE_AWARDED in types
    first_stage = next(
        i for i, e in enumerate(published) if e.event_type == EVENT_PROJECT_STAGE_COMPLETED
    )
    first_badge = next(
        i for i, e in enumerate(published) if e.event_type == EVENT_BADGE_AWARDED
    )
    assert first_stage < first_badge

    badges = client.get("/api/v1/me/badges")
    assert badges.status_code == 200
    bjson = badges.json()
    earned_codes = {e["badge_code"] for e in bjson["earned"]}
    assert BADGE_STAGE_DRAFT in earned_codes
    assert BADGE_STAGE_ACCEPTANCE in earned_codes
    assert BADGE_COURSE_C1 in earned_codes
    assert len(bjson["catalog"]) >= 5
    unlocked = {c["badge_code"] for c in bjson["catalog"] if c["unlocked"]}
    assert BADGE_COURSE_C1 in unlocked
    pending = [c for c in bjson["catalog"] if not c["unlocked"]]
    assert pending  # other course badges remain locked
    for item in bjson["earned"] + bjson["catalog"]:
        text = f"{item.get('title', '')}{item.get('description', '')}"
        for forbidden in FORBIDDEN_BADGE_COPY:
            assert forbidden not in text


def test_submit_idempotent(client: TestClient) -> None:
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    stages = client.get(f"/api/v1/goals/{goal_id}/project").json()["stages"]
    draft_id = stages[0]["id"]
    key = _idem_key()
    payload = {
        "artifact_refs": ["placeholder://a"],
        "checklist": {"has_artifact_link": True, "self_checked": True},
    }
    first = client.post(
        f"/api/v1/goals/{goal_id}/project/stages/{draft_id}/submit",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": key},
        json=payload,
    )
    second = client.post(
        f"/api/v1/goals/{goal_id}/project/stages/{draft_id}/submit",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": key},
        json=payload,
    )
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["events"]["project_stage_completed_id"] == second.json()[
        "events"
    ]["project_stage_completed_id"]
    # Same key different body → conflict.
    conflict = client.post(
        f"/api/v1/goals/{goal_id}/project/stages/{draft_id}/submit",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": key},
        json={**payload, "summary": "changed"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    # Badge awarded once.
    awards = get_badge_store().list_for_user("usr_t7")
    assert sum(1 for a in awards if a.badge_code == BADGE_STAGE_DRAFT) == 1


def test_submit_requires_csrf(client: TestClient) -> None:
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    draft_id = client.get(f"/api/v1/goals/{goal_id}/project").json()["stages"][0]["id"]
    resp = client.post(
        f"/api/v1/goals/{goal_id}/project/stages/{draft_id}/submit",
        headers={"Idempotency-Key": _idem_key()},
        json={
            "artifact_refs": ["placeholder://a"],
            "checklist": {"has_artifact_link": True, "self_checked": True},
        },
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "CSRF_FAILED"


def test_me_badges_empty_catalog(client: TestClient) -> None:
    _login(client)
    resp = client.get("/api/v1/me/badges")
    assert resp.status_code == 200
    body = resp.json()
    assert body["earned"] == []
    assert all(not c["unlocked"] for c in body["catalog"])
