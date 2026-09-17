"""T4.2 Dial HTTP smoke (DIAL-01/02, SAME-L2 E2E, GATE)."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.adapters.langgraph.orchestrator import (
    ClassroomGraphOrchestrator,
    reset_graph_orchestrator_for_tests,
)
from app.adapters.llm.fake_model import FakeModelGateway
from app.application.classroom_service import (
    ClassroomService,
    reset_classroom_service_for_tests,
)
from app.application.practice_service import reset_practice_service_for_tests
from app.core.auth import CSRF_HEADER
from app.core.classroom import (
    get_checkpoint_store,
    get_mastery_store,
    get_thread_store,
    reset_classroom_stores_for_tests,
)
from app.core.config import get_settings
from app.core.evidence import reset_evidence_store_for_tests
from app.core.goals import get_goal_store, reset_goal_store_for_tests
from app.core.practice import reset_practice_store_for_tests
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
    reset_classroom_stores_for_tests()
    reset_evidence_store_for_tests()
    reset_practice_store_for_tests()
    reset_graph_orchestrator_for_tests()
    reset_classroom_service_for_tests()
    reset_practice_service_for_tests()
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
    reset_evidence_store_for_tests()
    reset_practice_store_for_tests()
    reset_graph_orchestrator_for_tests()
    reset_classroom_service_for_tests()
    reset_practice_service_for_tests()
    reset_login_rate_limiter_for_tests()


def _login(client: TestClient, user_id: str = "usr_dial_t42") -> str:
    response = client.post(
        "/api/v1/auth/dev/login",
        json={"user_id": user_id, "display_name": "DialTester"},
    )
    assert response.status_code == 200
    settings = get_settings()
    csrf = client.cookies.get(settings.csrf_cookie_name)
    assert csrf
    return csrf


def _idem_key() -> str:
    return str(uuid.uuid4())


def _seed_active_goal(client: TestClient, csrf: str) -> str:
    created = client.post(
        "/api/v1/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"raw_text": "Learn LLM API calls"},
    )
    assert created.status_code == 201
    goal_id = str(created.json()["id"])
    clarify = client.post(
        f"/api/v1/goals/{goal_id}/clarify",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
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
                "node_count": 1,
                "nodes": [
                    {
                        "node_id": "sk_c1_01_api_call",
                        "order": 1,
                        "title": "调用聊天模型 API",
                        "prereqs": [],
                        "skipped": False,
                        "skip_reason": None,
                    }
                ],
            },
        }
    )
    store.put(goal)
    return goal_id


def _create_thread(client: TestClient, csrf: str, goal_id: str) -> Any:
    return client.post(
        f"/api/v1/goals/{goal_id}/classroom/thread",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
    )


def test_dial_01_02_help_then_turn_forces_explain(client: TestClient) -> None:
    """DIAL-01/02 E2E: help → next turn intensity/dial/action must be explain."""
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    created = _create_thread(client, csrf, goal_id)
    assert created.status_code == 201
    thread_id = created.json()["id"]
    assert created.json()["intensity"] == "hint"
    mastery_before = get_mastery_store().write_count

    help_resp = client.post(
        f"/api/v1/classroom/threads/{thread_id}/actions/help",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
    )
    assert help_resp.status_code == 200
    help_body = help_resp.json()
    assert help_body["intensity"] == "explain"
    assert help_body["dial"] == 0.0
    assert help_body["script_level"] == "L4"
    assert help_body["help_pending_retest"] is True
    assert "DIAL_HELP" in help_body["reason_codes"]
    assert help_body["force_action"] == "explain"

    snap = client.get(f"/api/v1/classroom/threads/{thread_id}")
    assert snap.status_code == 200
    assert snap.json()["intensity"] == "explain"
    assert snap.json()["dial"] == 0.0
    assert snap.json()["help_pending_retest"] is True

    # Default Fake wants hint/CHECKING; GATE must correct to explain.
    turn = client.post(
        f"/api/v1/classroom/threads/{thread_id}/turns",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"message": "我还是不懂，再讲一遍？"},
    )
    assert turn.status_code == 200
    body = turn.json()
    decision = body["decision"]
    assert decision["intensity"] == "explain"
    assert decision["dial"] == 0.0
    assert decision["action"] == "explain"
    assert "DIAL_HELP" in decision["reason_codes"]

    after = client.get(f"/api/v1/classroom/threads/{thread_id}")
    assert after.json()["intensity"] == "explain"
    assert after.json()["dial"] == 0.0
    assert after.json()["help_pending_retest"] is True

    events = get_thread_store().list_events(thread_id, limit=50)
    assert any(e.event_type == "help_requested" for e in events)
    assert any(e.event_type == "dial_policy_gate" for e in events)
    gate_events = [e for e in events if e.event_type == "dial_policy_gate"]
    assert any(
        "DIAL_GATE_HELP" in (e.payload.get("audit_codes") or []) for e in gate_events
    )
    assert get_mastery_store().write_count == mastery_before


def test_dial_same_l2_two_fails_remediating_e2e(client: TestClient) -> None:
    """DIAL SAME-L2 E2E: two Fake Judge misses → REMEDIATING + explain."""
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    created = _create_thread(client, csrf, goal_id)
    thread_id = created.json()["id"]

    first = client.post(
        f"/api/v1/classroom/threads/{thread_id}/turns",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"message": "我随便猜一个答案。"},
    )
    assert first.status_code == 200
    assert first.json()["phase"] == "CHECKING"
    snap1 = client.get(f"/api/v1/classroom/threads/{thread_id}")
    assert snap1.json()["same_level_attempt_count"] == 1
    assert snap1.json()["phase"] == "CHECKING"
    cp1 = get_checkpoint_store().get(snap1.json()["checkpoint_ref"])
    assert cp1 is not None
    assert cp1.graph_state["same_level_attempt_count"] == 1

    second = client.post(
        f"/api/v1/classroom/threads/{thread_id}/turns",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"message": "再猜一次还是错。"},
    )
    assert second.status_code == 200
    body = second.json()
    assert body["phase"] == "REMEDIATING"
    assert body["decision"]["proposed_transition"] == "REMEDIATING"
    assert body["decision"]["intensity"] == "explain"
    assert body["decision"]["dial"] == 0.0
    assert body["decision"]["action"] == "explain"
    assert "DIAL_SAME_L2" in body["decision"]["reason_codes"]

    snap2 = client.get(f"/api/v1/classroom/threads/{thread_id}")
    assert snap2.json()["phase"] == "REMEDIATING"
    assert snap2.json()["same_level_attempt_count"] >= 2
    assert snap2.json()["intensity"] == "explain"
    assert snap2.json()["dial"] == 0.0
    cp2 = get_checkpoint_store().get(snap2.json()["checkpoint_ref"])
    assert cp2 is not None
    assert cp2.graph_state["same_level_attempt_count"] >= 2
    assert cp2.graph_state["phase"] == "REMEDIATING"

    events = get_thread_store().list_events(thread_id, limit=50)
    check_events = [e for e in events if e.event_type == "check_result"]
    assert len(check_events) >= 2
    assert check_events[-1].payload.get("passed") is False
    assert check_events[-1].payload.get("force_remediating") is True


def test_dial_gate_rejects_fake_intensity_override_http(client: TestClient) -> None:
    """API-level DIAL-GATE: injected Fake challenge without evidence → stay hint."""
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    created = _create_thread(client, csrf, goal_id)
    thread_id = created.json()["id"]

    reset_graph_orchestrator_for_tests(
        ClassroomGraphOrchestrator(
            FakeModelGateway(force_intensity="challenge", force_dial=1.0)
        )
    )
    reset_classroom_service_for_tests(ClassroomService())

    turn = client.post(
        f"/api/v1/classroom/threads/{thread_id}/turns",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"message": "试着挑战我。"},
    )
    assert turn.status_code == 200
    decision = turn.json()["decision"]
    assert decision["intensity"] == "hint"
    assert decision["dial"] == 0.5
    assert "DIAL_UP_DENIED" in decision["reason_codes"]

    events = get_thread_store().list_events(thread_id, limit=50)
    gate_events = [e for e in events if e.event_type == "dial_policy_gate"]
    assert gate_events
    assert "DIAL_GATE_UP_NO_EVIDENCE" in (gate_events[-1].payload.get("audit_codes") or [])


def test_dial_check_pass_marker_resets_counter(client: TestClient) -> None:
    """Fake Judge pass marker clears same_level counter (DIAL-09 HTTP)."""
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    created = _create_thread(client, csrf, goal_id)
    thread_id = created.json()["id"]

    fail = client.post(
        f"/api/v1/classroom/threads/{thread_id}/turns",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"message": "错答"},
    )
    assert fail.status_code == 200
    assert (
        client.get(f"/api/v1/classroom/threads/{thread_id}").json()[
            "same_level_attempt_count"
        ]
        == 1
    )

    passed = client.post(
        f"/api/v1/classroom/threads/{thread_id}/turns",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"message": "这次对了 __CHECK_PASS__"},
    )
    assert passed.status_code == 200
    assert passed.json()["phase"] == "TEACHING"
    snap = client.get(f"/api/v1/classroom/threads/{thread_id}")
    assert snap.json()["same_level_attempt_count"] == 0
    assert snap.json()["phase"] == "TEACHING"
