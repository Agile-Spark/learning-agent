"""RELEASE-1.0 Classroom v2 skeleton — accept / journal / fencing."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.errors import AppError
from app.core.goals import get_goal_store
from app.main import app
from app.modules.classroom.contracts import AcceptRunCommand, ContextRef, CreateThreadCommand
from app.modules.classroom.domain.task_semantics import resolve_task_semantics
from app.modules.classroom.public import reset_classroom_v2_facade
from app.runtime.execution.lease import StaleFencingError, assert_fencing_valid
from tests.helpers.auth import login_as
from tests.helpers.learning import seed_confirmed_goal


@pytest.fixture(autouse=True)
def _reset_v2_store() -> None:
    reset_classroom_v2_facade()


def test_task_semantics_request_help_is_explicit() -> None:
    assert (
        resolve_task_semantics(intent="request_help", context_refs=[]) == "explicit_help"
    )


def test_task_semantics_user_turn_with_practice_ref() -> None:
    refs = [ContextRef(ref="ps_1", ref_type="practice_snapshot")]
    assert resolve_task_semantics(intent="user_turn", context_refs=refs) == "explain_execution"


def test_task_semantics_user_turn_general() -> None:
    assert resolve_task_semantics(intent="user_turn", context_refs=[]) == "general_tutor"


def test_accept_run_idempotent_and_journal_seq() -> None:
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_a",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_test_1",
    )
    key = str(uuid.uuid4())
    cmd = AcceptRunCommand(
        intent="user_turn",
        input={"text": "hello"},
        context_refs=[ContextRef(ref="ps_1", ref_type="practice_snapshot")],
    )
    r1 = facade.accept_run(
        owner_user_id="usr_a",
        thread_id=thread.thread_id,
        command=cmd,
        idempotency_key=key,
    )
    r2 = facade.accept_run(
        owner_user_id="usr_a",
        thread_id=thread.thread_id,
        command=cmd,
        idempotency_key=key,
    )
    assert r1.replayed is False
    assert r2.replayed is True
    assert r1.run_id == r2.run_id
    assert r1.task_semantics == "explain_execution"
    assert r1.status == "queued"

    view = facade.get_thread(owner_user_id="usr_a", thread_id=thread.thread_id)
    assert view is not None
    assert view.event_head == 1
    assert view.active_run_id == r1.run_id


def test_conflict_reject_second_active_run() -> None:
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_a",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_test_2",
    )
    cmd = AcceptRunCommand(intent="user_turn", input={"text": "a"})
    facade.accept_run(
        owner_user_id="usr_a",
        thread_id=thread.thread_id,
        command=cmd,
        idempotency_key=str(uuid.uuid4()),
    )
    with pytest.raises(AppError) as exc:
        facade.accept_run(
            owner_user_id="usr_a",
            thread_id=thread.thread_id,
            command=AcceptRunCommand(intent="user_turn", input={"text": "b"}),
            idempotency_key=str(uuid.uuid4()),
        )
    assert exc.value.code == "RUN_IN_FLIGHT"


def test_lease_claim_renew_and_stale_fencing() -> None:
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_a",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_test_3",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_a",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="request_help", input={}),
        idempotency_key=str(uuid.uuid4()),
    )
    assert accepted.task_semantics == "explicit_help"

    claim = facade.claim_run(worker_id="w1")
    assert claim is not None
    assert claim.run_id == accepted.run_id
    assert claim.fencing_token >= 1

    renewed = facade.renew_lease(
        run_id=claim.run_id,
        attempt_no=claim.attempt_no,
        worker_id="w1",
        fencing_token=claim.fencing_token,
    )
    assert renewed.fencing_token == claim.fencing_token

    with pytest.raises(AppError) as exc:
        facade.append_journal(
            thread_id=thread.thread_id,
            event_type="run.started",
            payload={"run_id": claim.run_id},
            run_id=claim.run_id,
            attempt_no=claim.attempt_no,
            expected_fencing_token=claim.fencing_token - 1,
        )
    assert exc.value.code == "STALE_FENCING"

    event = facade.append_journal(
        thread_id=thread.thread_id,
        event_type="run.started",
        payload={"run_id": claim.run_id},
        run_id=claim.run_id,
        attempt_no=claim.attempt_no,
        expected_fencing_token=claim.fencing_token,
    )
    assert event.seq == 2  # run.accepted=1, run.started=2


def test_assert_fencing_valid_rejects_zero() -> None:
    with pytest.raises(StaleFencingError):
        assert_fencing_valid(presented=0, current=0)


def test_api_v2_accept_run() -> None:
    client = TestClient(app)
    csrf = login_as(client, user_id="usr_v2")
    seed_confirmed_goal(
        goal_id="goal_v2", owner_user_id="usr_v2", version="personal:goal_v2:1"
    )
    create = client.post(
        "/api/v2/classroom/threads",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "goal_id": "goal_v2",
            "curriculum_version": "personal:goal_v2:1",
            "thread_id": "cth_api_1",
        },
    )
    assert create.status_code == 201, create.text
    thread_id = create.json()["thread_id"]


    key = str(uuid.uuid4())
    run = client.post(
        f"/api/v2/classroom/threads/{thread_id}/runs",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": key},
        json={
            "intent": "user_turn",
            "input": {"text": "explain this"},
            "context_refs": [{"ref": "ps_9", "ref_type": "practice_snapshot"}],
        },
    )
    assert run.status_code == 202, run.text
    body = run.json()
    assert body["status"] == "queued"
    assert body["task_semantics"] == "explain_execution"
    assert body["replayed"] is False

    replay = client.post(
        f"/api/v2/classroom/threads/{thread_id}/runs",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": key},
        json={
            "intent": "user_turn",
            "input": {"text": "explain this"},
            "context_refs": [{"ref": "ps_9", "ref_type": "practice_snapshot"}],
        },
    )
    assert replay.status_code == 202
    assert replay.json()["run_id"] == body["run_id"]
    assert replay.json()["replayed"] is True


def test_goal_classroom_entry_and_direct_thread_route_share_binding() -> None:
    client = TestClient(app)
    csrf = login_as(client, user_id="usr_goal_entry")
    seed_confirmed_goal(
        goal_id="goal_entry", owner_user_id="usr_goal_entry", version="personal:goal_entry:1"
    )
    stale_goal = get_goal_store().get("goal_entry")
    assert stale_goal is not None
    entry = client.post(
        "/api/v2/goals/goal_entry/classroom/enter",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "entry-key"},
    )
    assert entry.status_code == 200, entry.text
    assert entry.json()["goal_phase"] == "studying"
    replay = client.post(
        "/api/v2/goals/goal_entry/classroom/enter",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "entry-key"},
    )
    assert replay.json() == entry.json()
    direct = client.post(
        "/api/v2/classroom/threads",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "direct-key"},
        json={
            "goal_id": "goal_entry",
            "curriculum_version": "personal:goal_entry:1",
        },
    )
    assert direct.status_code == 201, direct.text
    assert direct.json()["thread_id"] == entry.json()["thread_id"]
    get_goal_store().put(stale_goal)
    assert client.get("/api/v2/goals/goal_entry").json()["goal_phase"] == "studying"
