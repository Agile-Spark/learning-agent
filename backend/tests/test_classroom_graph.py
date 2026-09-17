"""T4.1 classroom graph + checkpoint (GRAPH-01～12)."""

from __future__ import annotations

import ast
import inspect
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.adapters.langgraph.classroom_subgraph import teaching_decide
from app.adapters.langgraph.orchestrator import (
    ClassroomGraphOrchestrator,
    reset_graph_orchestrator_for_tests,
)
from app.adapters.llm.fake_model import FakeModelGateway
from app.application.classroom_service import (
    ClassroomService,
    reset_classroom_service_for_tests,
)
from app.core.auth import CSRF_HEADER
from app.core.classroom import (
    get_checkpoint_store,
    get_mastery_store,
    get_thread_store,
    reset_classroom_stores_for_tests,
)
from app.core.config import get_settings
from app.core.goals import get_goal_store, reset_goal_store_for_tests
from app.core.profiles import get_profile_store, reset_profile_store_for_tests
from app.core.rate_limit import reset_login_rate_limiter_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import reset_user_store_for_tests
from app.domain.classroom.status import ClassroomPhase
from app.domain.diagnostic.bank_v0_mock import DISCLAIMER
from app.domain.diagnostic.models import (
    CapabilitySummary,
    DiagnosticSnapshot,
    ThemeHint,
)
from app.domain.goal.status import GoalStatus
from app.domain.plan.catalog_v0_mock import DEFAULT_COURSE_VERSION_ID
from app.main import create_app
from app.ports.graph_orchestrator import DecideRequest, ScriptExcerpt
from app.ports.model_gateway import ModelRequest, PromptRef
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


def _login(client: TestClient, user_id: str = "usr_graph_t41") -> str:
    return login_as(client, user_id=user_id)


def _idem_key() -> str:
    return str(uuid.uuid4())


def _seed_active_goal(
    client: TestClient,
    csrf: str,
    *,
    course_version_id: str = DEFAULT_COURSE_VERSION_ID,
) -> str:
    """Force goal.active + locked course_version_id + plan_json path."""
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
    goal.course_version_id = course_version_id
    goal.apply_diagnostic_snapshot(snap)
    goal.apply_plan_json(
        {
            "schema_version": 1,
            "course_version_id": course_version_id,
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


def _create_thread(
    client: TestClient,
    csrf: str,
    goal_id: str,
    *,
    key: str | None = None,
) -> Any:
    return client.post(
        f"/api/v1/goals/{goal_id}/classroom/thread",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": key or _idem_key()},
    )


# --- GRAPH-01 ---


def test_graph_01_non_active_rejects_thread(client: TestClient) -> None:
    csrf = _login(client)
    created = client.post(
        "/api/v1/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"raw_text": "Learn something"},
    )
    assert created.status_code == 201
    goal_id = created.json()["id"]
    # Move to awaiting_confirmation without activating.
    store = get_goal_store()
    goal = store.get(goal_id)
    assert goal is not None
    goal.status = GoalStatus.awaiting_confirmation
    goal.course_version_id = None
    store.put(goal)

    denied = _create_thread(client, csrf, goal_id)
    assert denied.status_code == 422
    assert denied.json()["error"]["code"] == "GOAL_NOT_CONFIRMED"
    assert get_thread_store().get_by_goal(goal_id) is None
    assert len(get_checkpoint_store()._items) == 0  # noqa: SLF001


# --- GRAPH-02 / 03 / 04 / 11 ---


def test_graph_02_03_04_11_create_thread_idempotent_checkpoint_l0(
    client: TestClient,
) -> None:
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)

    first = _create_thread(client, csrf, goal_id)
    assert first.status_code == 201
    body = first.json()
    thread_id = body["id"]
    assert body["phase"] == "TEACHING"
    assert body["checkpoint_ref"]
    assert body["current_node_id"] == "sk_c1_01_api_call"
    assert body["course_version_id"] == DEFAULT_COURSE_VERSION_ID
    opening = body.get("opening_message") or ""
    assert "聊天模型" in opening or "调用" in opening

    # Same key replay → 200 same thread (thread already exists → 200).
    key = _idem_key()
    a = _create_thread(client, csrf, goal_id, key=key)
    assert a.status_code == 200
    assert a.json()["id"] == thread_id
    b = _create_thread(client, csrf, goal_id, key=key)
    assert b.status_code == 200
    assert b.json()["id"] == thread_id

    # Different key still same thread (one goal one thread).
    again = _create_thread(client, csrf, goal_id)
    assert again.status_code == 200
    assert again.json()["id"] == thread_id

    snap = client.get(f"/api/v1/classroom/threads/{thread_id}")
    assert snap.status_code == 200
    assert snap.json()["phase"] == "TEACHING"
    assert snap.json()["checkpoint_ref"]
    assert snap.json()["schema_version"] == 1

    cp = get_checkpoint_store().get(snap.json()["checkpoint_ref"])
    assert cp is not None
    assert cp.graph_state["script_level"] == "L0"
    assert cp.graph_state["phase"] == "TEACHING"
    assert cp.graph_state["course_version_id"] == DEFAULT_COURSE_VERSION_ID
    assert "mastery" not in cp.graph_state
    assert "profile" not in cp.graph_state


# --- GRAPH-05 ---


def test_graph_05_subgraph_node_no_session_returns_proposed_transition() -> None:
    adapter_root = (
        Path(__file__).resolve().parents[1] / "app" / "adapters" / "langgraph"
    )
    for path in adapter_root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.arg) and node.arg.lower() in {
                "session",
                "db_session",
            }:
                pytest.fail(f"{path} node arg looks like DB session: {node.arg}")
            if isinstance(node, ast.Name) and node.id in {
                "Session",
                "GoalStore",
            }:
                # Allow string annotations only via ast.Constant; Name means runtime.
                pytest.fail(f"{path} references forbidden symbol {node.id}")

    # teaching_decide signature must not include Session.
    sig = inspect.signature(teaching_decide)
    assert "session" not in sig.parameters
    assert "store" not in sig.parameters

    model = FakeModelGateway()
    partitions = {
        "trusted_curriculum": {
            "script_excerpt": {
                "node_id": "sk_c1_01_api_call",
                "script_id": "scr_sk_c1_01_api_call",
                "levels": {"L0": "hello L0"},
                "active_level": "L0",
            }
        },
        "untrusted_user": {"message": "我的答案"},
        "learner_summary": None,
        "graph_state": {"phase": "TEACHING"},
    }
    decision = teaching_decide(
        model=model,
        partitions=partitions,  # type: ignore[arg-type]
        model_policy_ref="teaching_decision_v0_fake",
    )
    assert hasattr(decision, "proposed_transition")
    assert decision.proposed_transition == "CHECKING"


def test_teaching_decide_coerces_malformed_dial_string() -> None:
    """Live models may echo intensity into dial (e.g. dial=\"explain\")."""

    class _Gateway:
        def complete(self, request: Any) -> Any:
            from app.ports.model_gateway import ModelResponse, PromptRef, TokenUsage

            return ModelResponse(
                structured={
                    "decision_id": "dec_bad_dial",
                    "action": "teach",
                    "script_level": 1,
                    "intensity": "explain",
                    "dial": "explain",
                    "reason_codes": [],
                    "proposed_transition": None,
                    "assessment_needed": False,
                },
                prompt_ref=PromptRef(id="teaching_decision", version="0.2.1"),
                usage=TokenUsage(1, 1, 2),
                raw_model_ref="test://bad_dial",
            )

    partitions = {
        "trusted_curriculum": {"script_excerpt": {"active_level": "L0", "levels": {}}},
        "untrusted_user": {"message": "hi"},
        "learner_summary": None,
        "graph_state": {},
    }
    decision = teaching_decide(
        model=_Gateway(),
        partitions=partitions,  # type: ignore[arg-type]
        model_policy_ref="teaching_decision_v0_live",
    )
    assert decision.dial == 0.0
    assert decision.intensity == "explain"
    assert decision.script_level == "L1"


# --- GRAPH-06 / 07 ---


def test_graph_06_07_decide_does_not_write_phase_service_applies(
    client: TestClient,
) -> None:
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    created = _create_thread(client, csrf, goal_id)
    assert created.status_code == 201
    thread_id = created.json()["id"]
    store = get_thread_store()
    before = store.get(thread_id)
    assert before is not None
    assert before.phase == ClassroomPhase.TEACHING

    orch = ClassroomGraphOrchestrator(
        FakeModelGateway(force_proposed_transition="REMEDIATING")
    )
    decision = orch.decide(
        DecideRequest(
            request_id="req_test",
            turn_id="turn_test",
            thread_id=thread_id,
            goal_id=goal_id,
            course_version_id=DEFAULT_COURSE_VERSION_ID,
            phase=ClassroomPhase.TEACHING,
            current_node_id="sk_c1_01_api_call",
            graph_state_snapshot={"phase": "TEACHING"},
            user_message="help",
            script_excerpt=ScriptExcerpt(
                node_id="sk_c1_01_api_call",
                script_id="scr",
                levels={"L0": "L0 text"},
                active_level="L0",
            ),
        )
    )
    assert decision.proposed_transition == "REMEDIATING"
    mid = store.get(thread_id)
    assert mid is not None
    assert mid.phase == ClassroomPhase.TEACHING  # GRAPH-06

    service = ClassroomService(orchestrator=orch)
    applied = service.apply_phase_transition(mid, decision.proposed_transition)
    assert applied.phase == ClassroomPhase.REMEDIATING  # GRAPH-07

    # Illegal transition → 422 and phase unchanged.
    denied_thread = store.get(thread_id)
    assert denied_thread is not None
    denied_thread.phase = ClassroomPhase.TEACHING
    store.put(denied_thread)
    with pytest.raises(Exception) as excinfo:
        service.apply_phase_transition(denied_thread, "COMPLETED")
    err = excinfo.value
    assert getattr(err, "code", None) == "STATE_TRANSITION_DENIED"
    assert store.get(thread_id).phase == ClassroomPhase.TEACHING  # type: ignore[union-attr]


# --- GRAPH-08 / turns / 12 ---


def test_graph_08_12_turn_no_mastery_and_decide_reply_order(
    client: TestClient,
) -> None:
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    created = _create_thread(client, csrf, goal_id)
    thread_id = created.json()["id"]
    opening = created.json().get("opening_message") or ""

    profile = get_profile_store().get_or_empty("usr_graph_t41")
    get_profile_store().put(profile)
    version_before = profile.profile_version
    mastery_before = get_mastery_store().write_count

    turn = client.post(
        f"/api/v1/classroom/threads/{thread_id}/turns",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"message": "我觉得要先配超时。"},
    )
    assert turn.status_code == 200
    body = turn.json()
    assert body["phase"] == "CHECKING"
    assert body["decision"]["proposed_transition"] == "CHECKING"
    assert body["assistant_message"]
    assert body["checkpoint_ref"]
    assert opening[:8] in body["assistant_message"] or "检查" in body["assistant_message"]

    assert get_mastery_store().write_count == mastery_before
    profile_after = get_profile_store().get("usr_graph_t41")
    assert profile_after is not None
    assert profile_after.profile_version == version_before

    snap = client.get(f"/api/v1/classroom/threads/{thread_id}")
    assert snap.json()["phase"] == "CHECKING"


# --- GRAPH-09 ---


def test_graph_09_checkpoint_restore_runtime_only(client: TestClient) -> None:
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    created = _create_thread(client, csrf, goal_id)
    ref = created.json()["checkpoint_ref"]
    service = ClassroomService()
    state = service.load_checkpoint_state(ref)
    payload = state.to_dict()
    assert payload["phase"] == "TEACHING"
    assert payload["current_node_id"] == "sk_c1_01_api_call"
    assert "dial" in payload
    assert "mastery" not in payload
    assert "profile" not in payload
    assert "goal_status" not in payload


# --- GRAPH-10 ---


def test_graph_10_cross_user_404(client: TestClient) -> None:
    csrf_a = _login(client, "usr_graph_a")
    goal_id = _seed_active_goal(client, csrf_a)
    created = _create_thread(client, csrf_a, goal_id)
    thread_id = created.json()["id"]

    csrf_b = _login(client, "usr_graph_b")
    denied_get = client.get(f"/api/v1/classroom/threads/{thread_id}")
    assert denied_get.status_code == 404
    denied_turn = client.post(
        f"/api/v1/classroom/threads/{thread_id}/turns",
        headers={CSRF_HEADER: csrf_b, "Idempotency-Key": _idem_key()},
        json={"message": "hi"},
    )
    assert denied_turn.status_code == 404
    denied_create = client.post(
        f"/api/v1/goals/{goal_id}/classroom/thread",
        headers={CSRF_HEADER: csrf_b, "Idempotency-Key": _idem_key()},
    )
    assert denied_create.status_code == 404


def test_graph_fake_model_request_fields_present() -> None:
    model = FakeModelGateway()
    req = ModelRequest(
        role="teaching_decision",
        prompt_ref=PromptRef(id="teaching_decision_v0_fake", version="0.1.0"),
        context={
            "trusted_curriculum": {
                "script_excerpt": {"levels": {"L0": "x"}, "active_level": "L0"}
            },
            "untrusted_user": {"message": None},
        },
        model_policy_ref="teaching_decision_v0_fake",
        timeout_ms=None,
        max_output_tokens=None,
        max_retries=None,
        fallback_model_policy_ref=None,
        max_cost_usd_per_request=None,
    )
    assert hasattr(req, "timeout_ms")
    assert hasattr(req, "max_cost_usd_per_request")
    resp = model.complete(req)
    assert resp.structured["proposed_transition"] is None


def test_create_thread_requires_csrf(client: TestClient) -> None:
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    no_csrf = client.post(
        f"/api/v1/goals/{goal_id}/classroom/thread",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "CSRF_FAILED"


def test_events_stream_available(client: TestClient) -> None:
    """T4.3: /events is text/event-stream (full SSE coverage in test_classroom_sse)."""
    from app.api.v1 import classroom_sse

    classroom_sse.SSE_TEST_MAX_LIVE_SECONDS = 0.3
    try:
        csrf = _login(client)
        goal_id = _seed_active_goal(client, csrf)
        created = _create_thread(client, csrf, goal_id)
        thread_id = created.json()["id"]
        with client.stream(
            "GET", f"/api/v1/classroom/threads/{thread_id}/events"
        ) as events:
            assert events.status_code == 200
            assert "text/event-stream" in events.headers.get("content-type", "")
            body = "".join(events.iter_text())
            assert "snapshot_hint" in body or "assistant_message" in body
    finally:
        classroom_sse.SSE_TEST_MAX_LIVE_SECONDS = None
