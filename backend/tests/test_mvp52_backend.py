"""MVP-5.2 backend API smoke: history, progress, context_meta, profile confirm."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.adapters.langgraph.orchestrator import reset_graph_orchestrator_for_tests
from app.application.classroom_service import reset_classroom_service_for_tests
from app.core.auth import CSRF_HEADER
from app.core.classroom import reset_classroom_stores_for_tests
from app.core.config import get_settings
from app.core.goals import get_goal_store, reset_goal_store_for_tests
from app.core.profiles import reset_profile_store_for_tests
from app.core.rate_limit import reset_login_rate_limiter_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import reset_user_store_for_tests
from app.domain.diagnostic.bank_v0_mock import DISCLAIMER
from app.domain.diagnostic.models import (
    CapabilitySummary,
    DiagnosticSnapshot,
    ThemeHint,
)
from app.domain.goal.status import GoalStatus
from app.domain.plan.catalog_v0_mock import DEFAULT_COURSE_VERSION_ID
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
    reset_classroom_stores_for_tests()
    reset_graph_orchestrator_for_tests()
    reset_classroom_service_for_tests()
    reset_login_rate_limiter_for_tests()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_goal_store_for_tests()
    reset_classroom_stores_for_tests()
    reset_graph_orchestrator_for_tests()
    reset_classroom_service_for_tests()
    reset_login_rate_limiter_for_tests()


def _idem() -> str:
    return str(uuid.uuid4())


def _seed_active_goal(client: TestClient, csrf: str) -> str:
    created = client.post(
        "/api/v1/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem()},
        json={"raw_text": "Learn LLM API calls"},
    )
    assert created.status_code == 201
    goal_id = str(created.json()["id"])
    clarify = client.post(
        f"/api/v1/goals/{goal_id}/clarify",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem()},
        json={"answers": {"tech_topic": "LLM prompt"}},
    )
    assert clarify.status_code == 200

    store = get_goal_store()
    goal = store.get(goal_id)
    assert goal is not None
    summary = CapabilitySummary(
        schema_version=1,
        bank_ref="diagnostic_bank_v0_mock",
        themes=[
            ThemeHint("C1", "solid_hint", ["dq_v0_01"]),
            ThemeHint("C2", "solid_hint", ["dq_v0_02"]),
            ThemeHint("C3", "solid_hint", ["dq_v0_03"]),
        ],
        narrative="稳健。",
        path_hint="继续。",
        confidence=0.9,
        disclaimer=DISCLAIMER,
    )
    snap = DiagnosticSnapshot(
        bank_ref="diagnostic_bank_v0_mock",
        bank_version="0.1.0",
        session_status="completed",
        answers=[],
        capability_summary=summary,
        misconceptions_candidates=[],
    )
    goal.status = GoalStatus.active
    goal.course_version_id = DEFAULT_COURSE_VERSION_ID
    goal.apply_diagnostic_snapshot(snap)
    goal.apply_plan_json(
        {
            "schema_version": 1,
            "course_version_id": DEFAULT_COURSE_VERSION_ID,
            "locked": True,
            "path": {
                "node_count": 2,
                "nodes": [
                    {
                        "node_id": "sk_c1_01_api_call",
                        "order": 1,
                        "title": "调用聊天模型 API",
                        "prereqs": [],
                        "skipped": False,
                        "skip_reason": None,
                    },
                    {
                        "node_id": "sk_c1_02_prompt",
                        "order": 2,
                        "title": "Prompt 基础",
                        "prereqs": [],
                        "skipped": False,
                        "skip_reason": None,
                    },
                ],
            },
        }
    )
    store.put(goal)
    return goal_id


def _create_thread(client: TestClient, csrf: str, goal_id: str) -> dict[str, Any]:
    resp = client.post(
        f"/api/v1/goals/{goal_id}/classroom/thread",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem()},
    )
    assert resp.status_code in {200, 201}, resp.text
    body: dict[str, Any] = resp.json()
    return body


def test_history_and_learning_progress(client: TestClient) -> None:
    csrf = login_as(client, user_id="usr_mvp52_hist")
    goal_id = _seed_active_goal(client, csrf)
    thread = _create_thread(client, csrf, goal_id)
    thread_id = thread["id"]
    assert thread["learning_progress"] is not None
    assert thread["learning_progress"]["projection"] == "path_index_v1"
    assert thread["learning_progress"]["total_count"] == 2
    assert thread["learning_progress"]["completed_count"] == 0

    turn = client.post(
        f"/api/v1/classroom/threads/{thread_id}/turns",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem()},
        json={"message": "请用 Python 例子讲一下"},
    )
    assert turn.status_code == 200, turn.text
    body = turn.json()
    assert body["context_meta"]["current_message_included"] is True
    assert "Python" in body["assistant_message"] or "python" in body[
        "assistant_message"
    ].lower()

    hist = client.get(f"/api/v1/classroom/threads/{thread_id}/history")
    assert hist.status_code == 200
    h = hist.json()
    assert h["thread_id"] == thread_id
    types = {e["type"] for e in h["events"]}
    assert "user_message" in types
    assert "assistant_message" in types

    goal = client.get(f"/api/v1/goals/{goal_id}")
    assert goal.status_code == 200
    assert goal.json()["learning_progress"]["projection"] == "path_index_v1"
    assert (
        goal.json()["learning_progress"]["completed_count"]
        == thread["learning_progress"]["completed_count"]
    )


def test_context_meta_second_turn_uses_history(client: TestClient) -> None:
    csrf = login_as(client, user_id="usr_mvp52_ctx")
    goal_id = _seed_active_goal(client, csrf)
    thr = _create_thread(client, csrf, goal_id)["id"]

    first = client.post(
        f"/api/v1/classroom/threads/{thr}/turns",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem()},
        json={"message": "我偏爱类比"},
    )
    assert first.status_code == 200, first.text
    second = client.post(
        f"/api/v1/classroom/threads/{thr}/turns",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem()},
        json={"message": "还是用公式吧"},
    )
    assert second.status_code == 200, second.text
    meta = second.json()["context_meta"]
    assert meta["context_used"] is True
    assert meta["recent_turns_injected"] >= 1
    assert "公式" in second.json()["assistant_message"]


def test_profile_confirm_and_no_structure(client: TestClient) -> None:
    csrf = login_as(client, user_id="usr_mvp52_prof")
    client.put(
        "/api/v1/me/profile/role",
        headers={CSRF_HEADER: csrf},
        json={"preset": "backend_developer"},
    )

    empty = client.post(
        "/api/v1/me/profile/confirm",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem()},
        json={},
    )
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "NO_STRUCTURED_DRAFT"

    chat = client.post(
        "/api/v1/me/profile/chat/turns",
        headers={CSRF_HEADER: csrf},
        json={"message": "I use Python and prefer Socratic hints"},
    )
    assert chat.status_code == 200, chat.text
    assert chat.json()["pending_draft"]["has_structure"] is True
    version_before = chat.json()["profile"]["profile_version"]
    stacks = chat.json()["profile"]["tech_basics"].get("mentioned_stacks")
    assert isinstance(stacks, list) and "python" in stacks

    confirm = client.post(
        "/api/v1/me/profile/confirm",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem()},
        json={"expected_profile_version": version_before},
    )
    assert confirm.status_code == 200, confirm.text
    assert confirm.json()["confirmed"] is True
    assert confirm.json()["profile"]["profile_version"] == version_before + 1
    assert confirm.json()["profile"]["pending_draft"]["has_structure"] is False
