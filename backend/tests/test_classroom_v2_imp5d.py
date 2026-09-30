"""IMP-5d：snapshot／journal 游标／SSE／cancel_requested。"""

from __future__ import annotations

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient

from app.api.v2 import classroom_sse
from app.api.v2.classroom_sse import iter_classroom_v2_sse
from app.core.config import get_settings
from app.core.session import get_session_store
from app.main import app
from app.modules.classroom.contracts import AcceptRunCommand, CreateThreadCommand
from app.modules.classroom.ports.teach_graph import TeachGraphResult
from app.modules.classroom.public import reset_classroom_v2_facade
from tests.helpers.auth import login_as
from tests.helpers.learning import seed_confirmed_goal


@pytest.fixture(autouse=True)
def _reset_v2_store() -> None:
    reset_classroom_v2_facade()
    classroom_sse.SSE_TEST_MAX_LIVE_SECONDS = 0.3


def test_snapshot_can_send_and_active_run() -> None:
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_a",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_snap_1",
    )
    empty = facade.get_snapshot(owner_user_id="usr_a", thread_id=thread.thread_id)
    assert empty.can_send is True
    assert empty.active_run is None
    assert empty.last_seq == 0

    accepted = facade.accept_run(
        owner_user_id="usr_a",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="user_turn", input={"text": "hi"}),
        idempotency_key=str(uuid.uuid4()),
    )
    snap = facade.get_snapshot(owner_user_id="usr_a", thread_id=thread.thread_id)
    assert snap.can_send is False
    assert snap.can_send_block_reason == "RUN_IN_FLIGHT"
    assert snap.active_run is not None
    assert snap.active_run.run_id == accepted.run_id
    assert snap.active_run.status == "queued"
    assert snap.last_seq == 1
    assert snap.recent_events[-1].type == "run.accepted"


def test_journal_after_seq_cursor() -> None:
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_a",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_j_1",
    )
    facade.accept_run(
        owner_user_id="usr_a",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="request_help", input={}),
        idempotency_key=str(uuid.uuid4()),
    )
    page0 = facade.list_journal_page(
        owner_user_id="usr_a", thread_id=thread.thread_id, after_seq=0
    )
    assert len(page0.events) == 1
    assert page0.events[0].seq == 1

    page1 = facade.list_journal_page(
        owner_user_id="usr_a", thread_id=thread.thread_id, after_seq=1
    )
    assert page1.events == []
    assert page1.last_seq == 1


def test_cancel_queued_goes_terminal() -> None:
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_a",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_c_q",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_a",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="user_turn", input={}),
        idempotency_key=str(uuid.uuid4()),
    )
    result = facade.request_cancel(
        owner_user_id="usr_a",
        run_id=accepted.run_id,
        idempotency_key=str(uuid.uuid4()),
    )
    assert result.status == "cancelled"
    assert result.cancel_requested is False

    snap = facade.get_snapshot(owner_user_id="usr_a", thread_id=thread.thread_id)
    assert snap.can_send is True
    assert snap.active_run is None
    types = [e.type for e in snap.recent_events]
    assert "run.cancelled" in types


def test_cancel_in_flight_sets_cancel_requested_and_fencing_cas() -> None:
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_a",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_c_r",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_a",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="user_turn", input={}),
        idempotency_key=str(uuid.uuid4()),
    )
    claim = facade.claim_run(worker_id="w1")
    assert claim is not None
    facade.mark_run_started(claim=claim)

    cancel = facade.request_cancel(
        owner_user_id="usr_a",
        run_id=accepted.run_id,
        idempotency_key=str(uuid.uuid4()),
    )
    assert cancel.status == "cancel_requested"
    assert cancel.cancel_requested is True

    snap = facade.get_snapshot(owner_user_id="usr_a", thread_id=thread.thread_id)
    assert snap.can_send is False
    assert snap.active_run is not None
    assert snap.active_run.cancel_requested is True

    # Worker 试图写成功终态 → 取消胜出
    facade.finalize_run(
        claim=claim,
        result=TeachGraphResult(
            terminal_status="succeeded",
            outcome="completed",
            original_task_completed=True,
            event_type="run.completed",
        ),
    )
    run = facade.get_run(accepted.run_id)
    assert run is not None
    assert run.status == "cancelled"
    assert run.outcome == "cancelled"
    after = facade.get_snapshot(owner_user_id="usr_a", thread_id=thread.thread_id)
    assert after.can_send is True


def test_api_snapshot_journal_cancel_sse() -> None:
    client = TestClient(app)
    csrf = login_as(client, user_id="usr_imp5d")
    seed_confirmed_goal(goal_id="g", owner_user_id="usr_imp5d", version="personal:g:1")
    create = client.post(
        "/api/v2/classroom/threads",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "goal_id": "g",
            "curriculum_version": "personal:g:1",
            "thread_id": "cth_api_imp5d",
        },
    )
    assert create.status_code == 201, create.text
    thread_id = create.json()["thread_id"]

    run = client.post(
        f"/api/v2/classroom/threads/{thread_id}/runs",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={"intent": "user_turn", "input": {"text": "x"}},
    )
    assert run.status_code == 202, run.text
    run_id = run.json()["run_id"]

    snap = client.get(f"/api/v2/classroom/threads/{thread_id}/snapshot")
    assert snap.status_code == 200, snap.text
    body = snap.json()
    assert body["last_seq"] == 1
    assert body["can_send"] is False
    assert body["active_run"]["run_id"] == run_id

    journal = client.get(
        f"/api/v2/classroom/threads/{thread_id}/journal",
        params={"after_seq": 0},
    )
    assert journal.status_code == 200
    assert len(journal.json()["events"]) == 1

    cancel = client.post(
        f"/api/v2/classroom/runs/{run_id}/cancel",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert cancel.status_code == 200, cancel.text
    assert cancel.json()["status"] == "cancelled"

    # SSE：短 live 窗口；应含 snapshot_hint + 已提交事件
    with client.stream(
        "GET",
        f"/api/v2/classroom/threads/{thread_id}/events",
        params={"after_seq": 0},
    ) as stream:
        assert stream.status_code == 200
        text = "".join(stream.iter_text())
    assert "snapshot_hint" in text
    assert "run.accepted" in text or "run.cancelled" in text


def test_sse_stops_after_session_revocation() -> None:
    client = TestClient(app)
    login_as(client, user_id="usr_sse_revoked")
    session_id = client.cookies.get(get_settings().session_cookie_name)
    assert session_id is not None
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_sse_revoked",
        command=CreateThreadCommand(goal_id="goal_sse_revoked", curriculum_version="cv"),
    )

    async def consume() -> None:
        stream = iter_classroom_v2_sse(
            facade,
            owner_user_id="usr_sse_revoked",
            thread_id=thread.thread_id,
            after_seq=0,
            session_id=session_id,
            max_live_seconds=1,
        )
        assert "snapshot_hint" in await anext(stream)
        get_session_store().revoke(session_id)
        with pytest.raises(StopAsyncIteration):
            await anext(stream)

    asyncio.run(consume())
