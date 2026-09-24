"""Durable Classroom job ownership and recovery invariants."""

import hashlib
import os
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.adapters.db.base import Base
from app.adapters.db.models import ClassroomThreadRow
from app.application.practice_service import PracticeService
from app.core.errors import AppError
from app.core.practice import CodeSnapshot, PracticeSession, PracticeStore
from app.main import app
from app.modules.classroom.adapters.memory import MemoryClassroomV2Store
from app.modules.classroom.adapters.orm import ClassroomOutboxRow, ClassroomRunJobRow
from app.modules.classroom.adapters.pg_uow import PgClassroomV2Store
from app.modules.classroom.contracts import (
    AcceptRunCommand,
    ApprovalDecisionCommand,
    ApprovalView,
    CreateThreadCommand,
)
from app.modules.classroom.ports import ClassroomV2StoreFactory, ThreadRecord
from app.modules.classroom.ports.teach_graph import TeachGraphResult
from app.modules.classroom.public import ClassroomV2Facade, reset_classroom_v2_facade
from app.modules.identity.public import IdentityService
from app.modules.practice.public import RESOURCE_POLICY_VERSION
from tests.helpers.auth import login_as


@pytest.fixture(params=["memory", "sqlite"])
def classroom_store(request: pytest.FixtureRequest) -> Iterator[ClassroomV2StoreFactory]:
    if request.param == "memory":
        yield MemoryClassroomV2Store()
        return
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield PgClassroomV2Store(sessionmaker(bind=engine))
    engine.dispose()


def _accepted(store: ClassroomV2StoreFactory) -> tuple[ClassroomV2Facade, str]:
    facade = ClassroomV2Facade(store)
    facade.create_thread(
        owner_user_id="usr_t2",
        command=CreateThreadCommand(goal_id="goal_t2", curriculum_version="cv_t2"),
        thread_id="cth_t2",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_t2",
        thread_id="cth_t2",
        command=AcceptRunCommand(intent="user_turn", input={"text": "hello"}),
        idempotency_key="t2-key",
    )
    return facade, accepted.run_id


def test_reenter_goal_reuses_existing_thread(classroom_store: ClassroomV2StoreFactory) -> None:
    facade = ClassroomV2Facade(classroom_store)
    command = CreateThreadCommand(goal_id="goal_reentry", curriculum_version="cv_reentry")
    first = facade.create_thread(owner_user_id="usr_t2", command=command)
    second = facade.create_thread(owner_user_id="usr_t2", command=command)
    assert second.thread_id == first.thread_id

    duplicate = ThreadRecord(
        thread_id="cth_duplicate",
        owner_user_id="usr_t2",
        goal_id="goal_reentry",
        curriculum_version="cv_reentry",
        business_version=0,
        active_run_id=None,
        event_head=0,
    )
    uow = classroom_store.begin()
    resolved = uow.create_thread_if_absent(duplicate)
    uow.commit()
    assert resolved is not None and resolved.thread_id == first.thread_id


@pytest.mark.skipif(
    not os.environ.get("LA_TEST_DATABASE_URL"),
    reason="Real PostgreSQL URL required for concurrent insert recovery",
)
def test_pg_concurrent_first_thread_create_returns_one_id() -> None:
    engine = create_engine(os.environ["LA_TEST_DATABASE_URL"])
    Base.metadata.create_all(engine)
    store = PgClassroomV2Store(sessionmaker(bind=engine))
    owner_user_id = f"usr_concurrent_{uuid.uuid4().hex}"
    goal_id = f"goal_concurrent_{uuid.uuid4().hex}"
    barrier = Barrier(8)

    def create_once() -> str:
        barrier.wait(timeout=10)
        return ClassroomV2Facade(store).create_thread(
            owner_user_id=owner_user_id,
            command=CreateThreadCommand(goal_id=goal_id, curriculum_version="cv"),
        ).thread_id

    try:
        with ThreadPoolExecutor(max_workers=8) as executor:
            thread_ids = list(executor.map(lambda _: create_once(), range(8)))
        assert len(set(thread_ids)) == 1
        with sessionmaker(bind=engine)() as session:
            rows = session.scalars(
                select(ClassroomThreadRow).where(ClassroomThreadRow.goal_id == goal_id)
            ).all()
            assert len(rows) == 1
            session.execute(delete(ClassroomThreadRow).where(ClassroomThreadRow.goal_id == goal_id))
            session.commit()
    finally:
        engine.dispose()


def test_job_reclaim_fences_prior_worker(classroom_store: ClassroomV2StoreFactory) -> None:
    facade, run_id = _accepted(classroom_store)
    first = facade.claim_run(worker_id="worker-one")
    assert first is not None
    uow = classroom_store.begin()
    job = uow.get_job(run_id)
    assert job is not None
    job.lease_until = datetime.now(UTC) - timedelta(seconds=1)
    uow.save_job(job)
    attempt = uow.get_attempt(run_id=run_id, attempt_no=first.attempt_no)
    assert attempt is not None
    attempt.lease_until = job.lease_until
    uow.save_attempt(attempt)
    uow.commit()

    second = facade.claim_run(worker_id="worker-two")
    assert second is not None
    assert second.run_id == run_id
    assert second.attempt_no == first.attempt_no + 1
    assert second.fencing_token > first.fencing_token
    with pytest.raises(AppError) as stale:
        facade.finalize_run(
            claim=first,
            result=TeachGraphResult(
                terminal_status="succeeded",
                outcome="completed",
                original_task_completed=True,
                event_type="run.completed",
            ),
        )
    assert stale.value.code == "STALE_FENCING"


def test_dispatched_job_requires_reconciliation(
    classroom_store: ClassroomV2StoreFactory,
) -> None:
    facade, run_id = _accepted(classroom_store)
    first = facade.claim_run(worker_id="worker-one")
    assert first is not None
    uow = classroom_store.begin()
    job = uow.get_job(run_id)
    assert job is not None
    job.lease_until = datetime.now(UTC) - timedelta(seconds=1)
    job.side_effect_dispatched = True
    uow.save_job(job)
    uow.commit()
    assert facade.claim_run(worker_id="worker-two") is None
    run = facade.get_run(run_id)
    assert run is not None and run.status == "reconciling"


def test_accept_persists_job_and_outbox_in_sqlite() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    store = PgClassroomV2Store(sessionmaker(bind=engine))
    _, run_id = _accepted(store)
    with sessionmaker(bind=engine)() as session:
        job = session.get(ClassroomRunJobRow, run_id)
        assert job is not None and job.status == "queued"
        events = session.scalars(select(ClassroomOutboxRow)).all()
        assert len(events) == 1
        assert events[0].event_type == "run.accepted"
    engine.dispose()


def _pending_approval(
    store: ClassroomV2StoreFactory,
) -> tuple[ClassroomV2Facade, str, ApprovalView]:
    content = "print(1)\n"
    snapshot_hash = "sha256:" + hashlib.sha256(content.encode()).hexdigest()
    practice_store = PracticeStore()
    practice_store.put_session(
        PracticeSession(id="practice-1", user_id="usr_t2", title="Practice")
    )
    practice_store.put_snapshot(
        CodeSnapshot(
            id="snapshot-1",
            practice_id="practice-1",
            user_id="usr_t2",
            object_key="practices/practice-1/snapshots/snapshot-1",
            checksum=snapshot_hash,
            language="python",
            content=content,
        )
    )
    _, run_id = _accepted(store)
    facade = ClassroomV2Facade(
        store, snapshot_port=PracticeService(store=practice_store)
    )
    claim = facade.claim_run(worker_id="worker-approval")
    assert claim is not None
    facade.mark_run_started(claim=claim)
    approval = facade.register_fixed_snapshot_approval(
        claim=claim,
        semantic_slot="practice-execution-1",
        practice_id="practice-1",
        snapshot_id="snapshot-1",
        snapshot_hash=snapshot_hash,
        parameter_hash="b" * 64,
        resource_policy_version=RESOURCE_POLICY_VERSION,
        authorization_version="auth-1",
        checkpoint_confirmed=True,
    )
    return facade, run_id, approval


def test_approval_decision_cas_and_replay(
    classroom_store: ClassroomV2StoreFactory,
) -> None:
    facade, run_id, approval = _pending_approval(classroom_store)
    command = ApprovalDecisionCommand(decision="approve", expected_version=1)
    decided = facade.decide_approval(
        owner_user_id="usr_t2", run_id=run_id,
        approval_id=approval.approval_id, command=command,
        idempotency_key="approval-key", authorization_version="auth-1",
    )
    assert decided.status == "approved"
    assert decided.version == 2
    replay = facade.decide_approval(
        owner_user_id="usr_t2", run_id=run_id,
        approval_id=approval.approval_id, command=command,
        idempotency_key="approval-key", authorization_version="auth-1",
    )
    assert replay == decided
    with pytest.raises(AppError) as conflict:
        facade.decide_approval(
            owner_user_id="usr_t2", run_id=run_id,
            approval_id=approval.approval_id, command=command,
            idempotency_key="other-key", authorization_version="auth-1",
        )
    assert conflict.value.code == "CONFLICT_REJECT"


def test_approval_rejects_changed_binding_and_other_owner(
    classroom_store: ClassroomV2StoreFactory,
) -> None:
    facade, run_id, approval = _pending_approval(classroom_store)
    with pytest.raises(AppError) as hidden:
        facade.get_approval(
            owner_user_id="usr_other", run_id=run_id, approval_id=approval.approval_id
        )
    assert hidden.value.status_code == 404
    with pytest.raises(AppError) as stale:
        facade.decide_approval(
            owner_user_id="usr_t2", run_id=run_id,
            approval_id=approval.approval_id,
            command=ApprovalDecisionCommand(decision="approve", expected_version=1),
            idempotency_key="approval-key", authorization_version="auth-2",
        )
    assert stale.value.code == "CONFLICT_REJECT"
    assert facade.get_approval(
        owner_user_id="usr_t2", run_id=run_id, approval_id=approval.approval_id
    ).status == "pending"


def test_approval_expiration_blocks_approval(
    classroom_store: ClassroomV2StoreFactory,
) -> None:
    facade, run_id, approval = _pending_approval(classroom_store)
    uow = classroom_store.begin()
    record = uow.get_approval(approval.approval_id)
    assert record is not None
    record.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    uow.save_approval(record)
    uow.commit()
    decided = facade.decide_approval(
        owner_user_id="usr_t2", run_id=run_id,
        approval_id=approval.approval_id,
        command=ApprovalDecisionCommand(decision="approve", expected_version=1),
        idempotency_key="expired-key", authorization_version="auth-1",
    )
    assert decided.status == "expired"


def test_approval_api_owner_csrf_and_cas(monkeypatch: pytest.MonkeyPatch) -> None:
    store = MemoryClassroomV2Store()
    reset_classroom_v2_facade(store)
    _, run_id, approval = _pending_approval(store)
    monkeypatch.setattr(
        IdentityService,
        "get_authorization_state",
        lambda self, user_id: SimpleNamespace(active=True, version="auth-1"),
        raising=False,
    )
    owner_client = TestClient(app)
    csrf = login_as(owner_client, user_id="usr_t2")
    path = f"/api/v2/classroom/runs/{run_id}/approvals/{approval.approval_id}"
    assert owner_client.get(path).json()["status"] == "pending"
    assert owner_client.post(
        f"{path}/decision",
        headers={"Idempotency-Key": "api-decision"},
        json={"decision": "reject", "expected_version": 1},
    ).status_code == 403
    decided = owner_client.post(
        f"{path}/decision",
        headers={"Idempotency-Key": "api-decision", "X-CSRF-Token": csrf},
        json={"decision": "reject", "expected_version": 1},
    )
    assert decided.status_code == 200, decided.text
    assert decided.json()["status"] == "rejected"
    other_client = TestClient(app)
    other_csrf = login_as(other_client, user_id="usr_other")
    assert other_client.get(path).status_code == 404
    assert other_client.post(
        f"{path}/decision",
        headers={"Idempotency-Key": "other-decision", "X-CSRF-Token": other_csrf},
        json={"decision": "approve", "expected_version": 1},
    ).status_code == 404
