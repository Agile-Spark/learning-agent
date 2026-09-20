"""T4.3 classroom SSE event stream."""

from __future__ import annotations

import json
import os
import queue
import time
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.adapters.langgraph.orchestrator import (
    get_graph_orchestrator,
    reset_graph_orchestrator_for_tests,
)
from app.api.v1 import classroom_sse
from app.application.classroom_service import reset_classroom_service_for_tests
from app.application.generation_gate import GenerationCancelled, cancel_event_var, emit_delta
from app.core.auth import CSRF_HEADER
from app.core.classroom import ThreadStore, reset_classroom_stores_for_tests
from app.core.config import get_settings
from app.core.goals import get_goal_store, reset_goal_store_for_tests
from app.core.profiles import reset_profile_store_for_tests
from app.core.rate_limit import reset_login_rate_limiter_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import reset_user_store_for_tests
from app.domain.classroom.models import ClassroomThread, LearningEvent, utc_now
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
from app.ports.graph_orchestrator import ReplyRequest, ReplyResult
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
    # Finite live window so TestClient can finish an SSE response.
    classroom_sse.SSE_TEST_MAX_LIVE_SECONDS = 0.4
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    classroom_sse.SSE_TEST_MAX_LIVE_SECONDS = None
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_goal_store_for_tests()
    reset_classroom_stores_for_tests()
    reset_graph_orchestrator_for_tests()
    reset_classroom_service_for_tests()
    reset_login_rate_limiter_for_tests()


def _login(client: TestClient, user_id: str = "usr_sse_t43") -> str:
    return login_as(client, user_id=user_id)


def _idem_key() -> str:
    return str(uuid.uuid4())


def _seed_active_goal(client: TestClient, csrf: str) -> str:
    created = client.post(
        "/api/v1/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"raw_text": "Learn SSE classroom stream"},
    )
    assert created.status_code == 201
    goal_id = str(created.json()["id"])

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


def _create_thread(client: TestClient, csrf: str, goal_id: str) -> dict[str, Any]:
    created = client.post(
        f"/api/v1/goals/{goal_id}/classroom/thread",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
    )
    assert created.status_code == 201
    body = created.json()
    assert isinstance(body, dict)
    return body


def _parse_sse_frames(raw: str) -> list[tuple[str, dict[str, Any]]]:
    frames: list[tuple[str, dict[str, Any]]] = []
    blocks = raw.split("\n\n")
    for block in blocks:
        lines = [ln for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        if all(ln.startswith(":") for ln in lines):
            continue
        event_type: str | None = None
        data_lines: list[str] = []
        for ln in lines:
            if ln.startswith("event:"):
                event_type = ln[len("event:") :].strip()
            elif ln.startswith("data:"):
                data_lines.append(ln[len("data:") :].strip())
        if event_type is None or not data_lines:
            continue
        payload = json.loads("\n".join(data_lines))
        frames.append((event_type, payload))
    return frames


def _read_sse(
    client: TestClient, url: str, *, headers: dict[str, str] | None = None
) -> list[tuple[str, dict[str, Any]]]:
    with client.stream("GET", url, headers=headers or {}) as response:
        assert response.status_code == 200
        assert "text/event-stream" in response.headers.get("content-type", "")
        body = "".join(response.iter_text())
    return _parse_sse_frames(body)


def test_sse_unauthenticated_401(client: TestClient) -> None:
    response = client.get("/api/v1/classroom/threads/thr_missing/events")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_sse_cross_user_404(client: TestClient) -> None:
    csrf_a = _login(client, "usr_sse_a")
    goal_id = _seed_active_goal(client, csrf_a)
    thread = _create_thread(client, csrf_a, goal_id)
    thread_id = thread["id"]

    _login(client, "usr_sse_b")
    denied = client.get(f"/api/v1/classroom/threads/{thread_id}/events")
    assert denied.status_code == 404
    assert denied.json()["error"]["code"] == "NOT_FOUND"


def test_sse_replay_opening_assistant_message(client: TestClient) -> None:
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    thread = _create_thread(client, csrf, goal_id)
    thread_id = thread["id"]

    frames = _read_sse(client, f"/api/v1/classroom/threads/{thread_id}/events")
    types = [t for t, _ in frames]
    assert "snapshot_hint" in types
    assert "assistant_message" in types
    opening = next(p for t, p in frames if t == "assistant_message")
    assert opening["thread_id"] == thread_id
    assert opening["type"] == "assistant_message"
    assert opening["event_id"]
    assert "text" in opening["data"]
    assert opening["data"].get("kind") == "opening"


def test_sse_last_event_id_no_duplicate_after_turn(client: TestClient) -> None:
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    thread = _create_thread(client, csrf, goal_id)
    thread_id = thread["id"]

    first = _read_sse(client, f"/api/v1/classroom/threads/{thread_id}/events")
    opening_ids = [p["event_id"] for t, p in first if t == "assistant_message"]
    assert opening_ids
    last_id = opening_ids[-1]

    turn = client.post(
        f"/api/v1/classroom/threads/{thread_id}/turns",
        headers={
            CSRF_HEADER: csrf,
            "Idempotency-Key": _idem_key(),
            "Content-Type": "application/json",
        },
        json={"message": "我想先理解超时配置。"},
    )
    assert turn.status_code == 200

    resumed = _read_sse(
        client,
        f"/api/v1/classroom/threads/{thread_id}/events",
        headers={"Last-Event-ID": last_id},
    )
    durable_ids = [p["event_id"] for t, p in resumed if t != "snapshot_hint" and "event_id" in p]
    assert last_id not in durable_ids
    assert any(t == "assistant_message" and p["event_id"] != last_id for t, p in resumed)


def test_sse_last_event_id_query_param(client: TestClient) -> None:
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    thread = _create_thread(client, csrf, goal_id)
    thread_id = thread["id"]

    first = _read_sse(client, f"/api/v1/classroom/threads/{thread_id}/events")
    last_id = next(p["event_id"] for t, p in first if t == "assistant_message")

    turn = client.post(
        f"/api/v1/classroom/threads/{thread_id}/turns",
        headers={
            CSRF_HEADER: csrf,
            "Idempotency-Key": _idem_key(),
            "Content-Type": "application/json",
        },
        json={"message": "再讲一层。"},
    )
    assert turn.status_code == 200

    resumed = _read_sse(
        client,
        f"/api/v1/classroom/threads/{thread_id}/events?Last-Event-ID={last_id}",
    )
    durable_ids = [p["event_id"] for t, p in resumed if t != "snapshot_hint"]
    assert last_id not in durable_ids
    assert any(t == "assistant_message" for t, _ in resumed)


def test_thread_store_publishes_after_append() -> None:
    """ADR-008 process-local: subscribers see events only after append returns."""
    store = ThreadStore()
    now = utc_now()
    thread = ClassroomThread(
        id="thr_pub",
        goal_id="goal_pub",
        owner_user_id="usr_pub",
        course_version_id=DEFAULT_COURSE_VERSION_ID,
        phase=ClassroomPhase.TEACHING,
        current_node_id="sk_c1_01_api_call",
        created_at=now,
        updated_at=now,
    )
    store.put(thread)
    waiter = store.subscribe("thr_pub")
    event = LearningEvent(
        id="evt_pub_1",
        thread_id="thr_pub",
        event_type="assistant_message",
        payload={"text": "hello", "kind": "opening"},
        created_at=now,
    )
    stored = store.append_event(event)
    assert stored.id == "evt_pub_1"
    got = waiter.get(timeout=1.0)
    assert got.id == "evt_pub_1"
    assert got.event_type == "assistant_message"
    with pytest.raises(queue.Empty):
        waiter.get(timeout=0.05)
    store.unsubscribe("thr_pub", waiter)


def test_sse_turn_then_subscribe_sees_new_events(client: TestClient) -> None:
    """Turn completes first; a new subscriber sees the new durable events."""
    csrf = _login(client)
    goal_id = _seed_active_goal(client, csrf)
    thread = _create_thread(client, csrf, goal_id)
    thread_id = thread["id"]

    before = _read_sse(client, f"/api/v1/classroom/threads/{thread_id}/events")
    before_ids = {p["event_id"] for t, p in before if t != "snapshot_hint"}

    turn = client.post(
        f"/api/v1/classroom/threads/{thread_id}/turns",
        headers={
            CSRF_HEADER: csrf,
            "Idempotency-Key": _idem_key(),
            "Content-Type": "application/json",
        },
        json={"message": "after subscribe window"},
    )
    assert turn.status_code == 200

    after = _read_sse(client, f"/api/v1/classroom/threads/{thread_id}/events")
    after_msgs = [
        p for t, p in after if t == "assistant_message" and p["event_id"] not in before_ids
    ]
    assert after_msgs
    assert time.time() > 0


def test_disconnect_does_not_commit_partial_reply(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Closing the turn stream before reply returns must not save that reply."""
    csrf = _login(client, "usr_sse_disconnect")
    goal_id = _seed_active_goal(client, csrf)
    thread_id = _create_thread(client, csrf, goal_id)["id"]
    before = client.get(f"/api/v1/classroom/threads/{thread_id}/history")
    assert before.status_code == 200
    before_assistants = [
        event for event in before.json()["events"] if event["type"] == "assistant_message"
    ]
    partial = "半成品不应落库"
    orchestrator = get_graph_orchestrator()

    def blocking_reply(_request: ReplyRequest) -> ReplyResult:
        emit_delta("assistant_message", partial)
        event = cancel_event_var.get()
        assert event is not None
        assert event.wait(timeout=3)
        raise GenerationCancelled()

    monkeypatch.setattr(orchestrator, "reply", blocking_reply)
    chunks: list[str] = []
    with client.stream(
        "POST",
        f"/api/v1/classroom/threads/{thread_id}/turns",
        headers={
            CSRF_HEADER: csrf,
            "Idempotency-Key": _idem_key(),
            "Content-Type": "application/json",
        },
        json={"message": "断开后不要把半成品写进课堂"},
    ) as response:
        assert response.status_code == 200
        for chunk in response.iter_text():
            chunks.append(chunk)
            if partial in "".join(chunks):
                break

    assert any(partial in chunk for chunk in chunks)
    history = client.get(f"/api/v1/classroom/threads/{thread_id}/history")
    assert history.status_code == 200
    events = history.json()["events"]
    assistants = [event for event in events if event["type"] == "assistant_message"]
    assert len(assistants) == len(before_assistants)
    assert all(partial not in (event["data"].get("text") or "") for event in assistants)
    assert any(
        event["type"] == "user_message"
        and event["data"].get("text") == "断开后不要把半成品写进课堂"
        for event in events
    )
