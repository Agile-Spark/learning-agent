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
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.adapters.db.base import Base
from app.adapters.db.models import ClassroomThreadRow, LearningGoal
from app.adapters.db.transaction import PgModuleTransaction
from app.adapters.sandbox.mock_sandbox import MockSandboxAdapter
from app.application.practice_service import PracticeService
from app.core.config import Settings
from app.core.errors import AppError
from app.core.practice import CodeSnapshot, PracticeSession, PracticeStore
from app.main import app
from app.modules.classroom.adapters.memory import MemoryClassroomV2Store
from app.modules.classroom.adapters.orm import (
    AgentRunRow,
    ClassroomEventJournalRow,
    ClassroomOutboxRow,
    ClassroomRunJobRow,
)
from app.modules.classroom.adapters.pg_uow import PgClassroomV2Store
from app.modules.classroom.contracts import (
    AcceptRunCommand,
    ApprovalDecisionCommand,
    ApprovalView,
    CreateThreadCommand,
)
from app.modules.classroom.ports import (
    AttemptRecord,
    ClassroomV2StoreFactory,
    JournalEventRecord,
    RunJobRecord,
    RunRecord,
    ThreadRecord,
)
from app.modules.classroom.ports.teach_graph import TeachGraphResult
from app.modules.classroom.public import ClassroomV2Facade, reset_classroom_v2_facade
from app.modules.dependency_job.adapters.orm import CurriculumResourceRow, DependencyJobRow
from app.modules.dependency_job.adapters.pg_uow import PgDependencyJobStore
from app.modules.dependency_job.ports import CurriculumResourceRecord, DependencyJobRecord
from app.modules.identity.public import IdentityService
from app.modules.practice.public import RESOURCE_POLICY_VERSION
from app.workers.handlers.classroom_sandbox_dispatch import drain_classroom_sandbox_dispatch
from tests.helpers.auth import login_as


def _seed_goal(engine: Engine, *, goal_id: str, owner_user_id: str) -> None:
    with sessionmaker(bind=engine)() as session:
        session.add(
            LearningGoal(
                id=goal_id,
                owner_user_id=owner_user_id,
                raw_text="Classroom test",
                status="active",
                goal_phase="studying",
                parsed_fields={},
            )
        )
        session.commit()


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
    for goal_id in ("goal_t2", "goal_reentry"):
        _seed_goal(engine, goal_id=goal_id, owner_user_id="usr_t2")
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
    _seed_goal(engine, goal_id=goal_id, owner_user_id=owner_user_id)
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
    _seed_goal(engine, goal_id="goal_t2", owner_user_id="usr_t2")
    store = PgClassroomV2Store(sessionmaker(bind=engine))
    _, run_id = _accepted(store)
    with sessionmaker(bind=engine)() as session:
        job = session.get(ClassroomRunJobRow, run_id)
        assert job is not None and job.status == "queued"
        events = session.scalars(select(ClassroomOutboxRow)).all()
        assert len(events) == 1
        assert events[0].event_type == "run.accepted"
    engine.dispose()


def test_orphan_job_is_quarantined_without_goal_fence() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as session:
        session.add(ClassroomRunJobRow(run_id="run_orphan", status="queued"))
        session.commit()
    store = PgClassroomV2Store(sessionmaker(bind=engine))
    facade = ClassroomV2Facade(store)

    assert facade.claim_run(worker_id="worker-orphan") is None
    with sessionmaker(bind=engine)() as session:
        job = session.get(ClassroomRunJobRow, "run_orphan")
        assert job is not None and job.status == "done"
    engine.dispose()


def test_pg_uow_rolls_back_cross_entity_runtime_write_set() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    _seed_goal(engine, goal_id="goal_rollback", owner_user_id="usr_rollback")
    store = PgClassroomV2Store(sessionmaker(bind=engine))
    facade = ClassroomV2Facade(store)
    thread = facade.create_thread(
        owner_user_id="usr_rollback",
        command=CreateThreadCommand(goal_id="goal_rollback", curriculum_version="cv"),
        thread_id="cth_rollback",
    )

    uow = store.begin()
    run = RunRecord(
        run_id="run_rollback",
        thread_id=thread.thread_id,
        owner_user_id="usr_rollback",
        intent="user_turn",
        status="queued",
        active_attempt=1,
    )
    uow.save_run(run)
    uow.save_attempt(
        AttemptRecord(
            attempt_id="att_rollback",
            run_id=run.run_id,
            attempt_no=1,
        )
    )
    uow.save_job(RunJobRecord(run_id=run.run_id))
    event = JournalEventRecord(
        event_id="evt_rollback",
        thread_id=thread.thread_id,
        seq=1,
        event_type="run.accepted",
        payload={"run_id": run.run_id},
        run_id=run.run_id,
    )
    uow.append_journal(event)
    uow.append_journal(event)
    uow.append_outbox(
        event_id=event.event_id,
        run_id=run.run_id,
        event_type=event.event_type,
    )
    with pytest.raises(IntegrityError):
        uow.commit()

    with sessionmaker(bind=engine)() as session:
        assert session.get(AgentRunRow, run.run_id) is None
        assert session.get(ClassroomRunJobRow, run.run_id) is None
        assert session.get(ClassroomOutboxRow, event.event_id) is None
        assert session.get(ClassroomEventJournalRow, event.event_id) is None
        row = session.get(ClassroomThreadRow, thread.thread_id)
        assert row is not None and row.event_head == 0
    engine.dispose()


def test_shared_pg_transaction_rolls_back_classroom_and_dependency_modules() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    _seed_goal(engine, goal_id="goal_cross_module", owner_user_id="usr_cross_module")
    session_factory = sessionmaker(bind=engine)
    classroom_store = PgClassroomV2Store(session_factory)
    dependency_store = PgDependencyJobStore(session_factory)
    facade = ClassroomV2Facade(classroom_store)
    thread = facade.create_thread(
        owner_user_id="usr_cross_module",
        command=CreateThreadCommand(goal_id="goal_cross_module", curriculum_version="cv"),
        thread_id="cth_cross_module",
    )

    transaction = PgModuleTransaction(session_factory)
    classroom_uow = classroom_store.begin_in_session(transaction.session)
    dependency_uow = dependency_store.begin_in_session(transaction.session)
    run = RunRecord(
        run_id="run_cross_module",
        thread_id=thread.thread_id,
        owner_user_id="usr_cross_module",
        intent="user_turn",
        status="queued",
        active_attempt=1,
    )
    classroom_uow.save_run(run)
    classroom_uow.append_journal(
        JournalEventRecord(
            event_id="evt_cross_module",
            thread_id=thread.thread_id,
            seq=1,
            event_type="run.accepted",
            payload={},
            run_id=run.run_id,
        )
    )
    classroom_uow.append_journal(
        JournalEventRecord(
            event_id="evt_cross_module",
            thread_id=thread.thread_id,
            seq=2,
            event_type="run.duplicate",
            payload={},
            run_id=run.run_id,
        )
    )
    with transaction.session.no_autoflush:
        dependency_uow.save_resource(
            CurriculumResourceRecord(
                resource_id="resource_cross_module",
                owner_user_id="usr_cross_module",
            )
        )
        dependency_uow.save_job(
            DependencyJobRecord(
                job_id="job_cross_module",
                task_type="curriculum.plan",
                idempotency_key="idem_cross_module",
                owner_user_id="usr_cross_module",
                resource_id="resource_cross_module",
                input_snapshot_ref="snapshot_cross_module",
                expected_resource_version=1,
                concurrency_policy="reject_if_active",
                timeout_seconds=120,
            )
        )
    with pytest.raises(IntegrityError):
        transaction.commit()

    with session_factory() as session:
        assert session.get(AgentRunRow, run.run_id) is None
        assert session.get(ClassroomEventJournalRow, "evt_cross_module") is None
        assert session.get(CurriculumResourceRow, "resource_cross_module") is None
        assert session.get(DependencyJobRow, "job_cross_module") is None
    engine.dispose()


def test_sandbox_dispatch_outbox_claim_lease_and_ack(
    classroom_store: ClassroomV2StoreFactory,
) -> None:
    facade, run_id = _accepted(classroom_store)
    thread = facade.get_thread(owner_user_id="usr_t2", thread_id="cth_t2")
    assert thread is not None
    uow = classroom_store.begin()
    event_id = "evt_dispatch_claim"
    uow.append_journal(
        JournalEventRecord(
            event_id=event_id,
            thread_id=thread.thread_id,
            seq=thread.event_head + 1,
            event_type="sandbox.dispatch_requested",
            payload={"action_id": "act_claim"},
            run_id=run_id,
        )
    )
    uow.append_outbox(
        event_id=event_id, run_id=run_id, event_type="sandbox.dispatch_requested"
    )
    uow.commit()

    claim = classroom_store.begin()
    first = claim.claim_sandbox_dispatch(worker_id="sandbox-a")
    claim.commit()
    assert first is not None and first.payload["action_id"] == "act_claim"
    second = classroom_store.begin().claim_sandbox_dispatch(worker_id="sandbox-b")
    assert second is None
    ack = classroom_store.begin()
    ack.ack_sandbox_dispatch(event_id=event_id, worker_id="sandbox-a", delivered=True)
    ack.commit()
    assert classroom_store.begin().claim_sandbox_dispatch(worker_id="sandbox-b") is None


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


def test_approved_snapshot_consumes_once_and_ingests_bounded_result(
    classroom_store: ClassroomV2StoreFactory,
) -> None:
    facade, run_id, approval = _pending_approval(classroom_store)
    facade.decide_approval(
        owner_user_id="usr_t2",
        run_id=run_id,
        approval_id=approval.approval_id,
        command=ApprovalDecisionCommand(decision="approve", expected_version=1),
        idempotency_key="approve-for-dispatch",
        authorization_version="auth-1",
    )
    settings = Settings(
        app_env="test",
        sandbox_new_jobs_enabled=True,
        sandbox_hard_limits_verified=True,
        sandbox_cpu_limit_millicores=500,
        sandbox_memory_limit_mb=512,
        sandbox_disk_limit_mb=128,
        sandbox_process_limit=32,
    )
    intent = facade.consume_approval_for_dispatch(
        approval_id=approval.approval_id,
        authorization_version="auth-1",
        settings=settings,
    )
    replay = facade.consume_approval_for_dispatch(
        approval_id=approval.approval_id,
        authorization_version="auth-1",
        settings=settings,
    )
    assert replay == intent
    assert intent.execution_token.startswith("etok_")

    with pytest.raises(AppError) as bad_token:
        facade.ingest_sandbox_result(
            action_id=intent.action_id,
            execution_token="etok_wrong",
            result_payload={"status": "succeeded"},
            idempotency_key="result-1",
        )
    assert bad_token.value.code == "TOOL_TOKEN_REJECT"

    receipt = facade.ingest_sandbox_result(
        action_id=intent.action_id,
        execution_token=intent.execution_token,
        result_payload={
            "status": "succeeded",
            "stdout": "x" * 5000,
            "test_results": [{"test_id": "t1", "passed": True}],
        },
        idempotency_key="result-1",
    )
    assert receipt.status == "succeeded"
    assert receipt.replayed is False
    result_replay = facade.ingest_sandbox_result(
        action_id=intent.action_id,
        execution_token=intent.execution_token,
        result_payload={"status": "failed"},
        idempotency_key="result-1",
    )
    assert result_replay.replayed is True
    assert result_replay.status == "succeeded"

    action = classroom_store.begin().get_action(intent.action_id)
    assert action is not None
    assert action.status == "succeeded"
    assert len(action.result_payload["stdout"]) == 2000


def test_approved_snapshot_does_not_consume_when_hard_limits_are_unverified(
    classroom_store: ClassroomV2StoreFactory,
) -> None:
    facade, run_id, approval = _pending_approval(classroom_store)
    facade.decide_approval(
        owner_user_id="usr_t2",
        run_id=run_id,
        approval_id=approval.approval_id,
        command=ApprovalDecisionCommand(decision="approve", expected_version=1),
        idempotency_key="approve-unverified",
        authorization_version="auth-1",
    )
    with pytest.raises(AppError) as error:
        facade.consume_approval_for_dispatch(
            approval_id=approval.approval_id,
            authorization_version="auth-1",
        )
    assert error.value.code == "SANDBOX_UNAVAILABLE"
    assert facade.get_approval(
        owner_user_id="usr_t2", run_id=run_id, approval_id=approval.approval_id
    ).status == "approved"


def test_sandbox_worker_consumes_classroom_dispatch_outbox(
    classroom_store: ClassroomV2StoreFactory,
) -> None:
    facade, run_id, approval = _pending_approval(classroom_store)
    facade.decide_approval(
        owner_user_id="usr_t2",
        run_id=run_id,
        approval_id=approval.approval_id,
        command=ApprovalDecisionCommand(decision="approve", expected_version=1),
        idempotency_key="approve-worker",
        authorization_version="auth-1",
    )
    settings = Settings(
        app_env="test",
        sandbox_new_jobs_enabled=True,
        sandbox_hard_limits_verified=True,
        sandbox_cpu_limit_millicores=500,
        sandbox_memory_limit_mb=512,
        sandbox_disk_limit_mb=128,
        sandbox_process_limit=32,
    )
    intent = facade.consume_approval_for_dispatch(
        approval_id=approval.approval_id,
        authorization_version="auth-1",
        settings=settings,
    )
    processed = drain_classroom_sandbox_dispatch(
        worker_id="sandbox-worker-test",
        sandbox=MockSandboxAdapter(),
        store_factory=classroom_store,
        snapshot_port=facade._snapshot_port,
    )
    assert processed == 1
    action = classroom_store.begin().get_action(intent.action_id)
    assert action is not None and action.status == "failed"


def test_outbox_failure_releases_lease_for_next_worker_without_spin(
    classroom_store: ClassroomV2StoreFactory,
) -> None:
    facade, run_id, approval = _pending_approval(classroom_store)
    facade.decide_approval(
        owner_user_id="usr_t2",
        run_id=run_id,
        approval_id=approval.approval_id,
        command=ApprovalDecisionCommand(decision="approve", expected_version=1),
        idempotency_key="approve-retry",
        authorization_version="auth-1",
    )
    settings = Settings(
        app_env="test",
        sandbox_new_jobs_enabled=True,
        sandbox_hard_limits_verified=True,
        sandbox_cpu_limit_millicores=500,
        sandbox_memory_limit_mb=512,
        sandbox_disk_limit_mb=128,
        sandbox_process_limit=32,
    )
    facade.consume_approval_for_dispatch(
        approval_id=approval.approval_id,
        authorization_version="auth-1",
        settings=settings,
    )
    sink_calls: list[str] = []

    def failing_sink(**kwargs: object) -> None:
        sink_calls.append(str(kwargs["action_id"]))
        raise RuntimeError("internal result endpoint unavailable")

    processed = drain_classroom_sandbox_dispatch(
        max_jobs=16,
        worker_id="sandbox-worker-a",
        sandbox=MockSandboxAdapter(),
        store_factory=classroom_store,
        snapshot_port=facade._snapshot_port,
        result_sink=failing_sink,
    )
    assert processed == 1
    assert len(sink_calls) == 1

    takeover = classroom_store.begin()
    reclaimed = takeover.claim_sandbox_dispatch(worker_id="sandbox-worker-b")
    takeover.rollback()
    assert reclaimed is not None
    assert reclaimed.attempts == 2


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
