"""Classroom v2 PostgreSQL UoW（IMP-8a）。

``DATABASE_URL`` + session factory 就绪时由 factory 选用；pytest／无 DB 仍走 Memory。

Claim：PostgreSQL 方言对 ``agent_run`` 使用 ``FOR UPDATE SKIP LOCKED``；
SQLite／其他方言回退为普通 SELECT（测试骨架；生产须 PG）。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.db.models import ClassroomThreadRow, LearningGoal
from app.core.errors import AppError
from app.core.goal_read_only import assert_goal_writes_enabled
from app.modules.classroom.adapters.orm import (
    AgentActionRow,
    AgentApprovalRow,
    AgentAttemptRow,
    AgentRunRow,
    ClassroomEventJournalRow,
    ClassroomOutboxRow,
    ClassroomRunJobRow,
)
from app.modules.classroom.ports import (
    ActionRecord,
    ApprovalRecord,
    AttemptRecord,
    ClassroomV2UnitOfWork,
    JournalEventRecord,
    RunJobRecord,
    RunRecord,
    SandboxDispatchOutboxRecord,
    ThreadRecord,
)

# MVP 列默认值：v2 ThreadRecord 不暴露 phase／node；写入既有 classroom_thread 时填安全占位。
_V2_THREAD_PHASE = "teaching"
_V2_THREAD_NODE = "v2.placeholder"
_V2_INTENSITY = "hint"
_V2_SCRIPT = "L0"


class PgClassroomV2Store:
    """每次 ``begin()`` 开独立 Session；``commit``／``rollback`` 闭合事务。"""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def begin(self) -> ClassroomV2UnitOfWork:
        return _PgUoW(self._session_factory())

    def begin_in_session(self, session: Session) -> ClassroomV2UnitOfWork:
        """Join a caller-owned transaction shared with another module."""
        return _PgUoW(session, owns_session=False)

    def reset(self) -> None:
        """测试辅助：无进程内缓存可清；保留接口与 Memory 对齐。"""
        return None


class _PgUoW:
    def __init__(self, session: Session, *, owns_session: bool = True) -> None:
        self._session = session
        self._owns_session = owns_session
        self._closed = False
        self._touched_thread_ids: set[str] = set()
        self._touched_run_ids: set[str] = set()
        self._touched_goal_ids: set[str] = set()
        self._created_goal_ids: set[str] = set()

    # --- Thread ---

    def get_thread(self, thread_id: str) -> ThreadRecord | None:
        row = self._session.get(ClassroomThreadRow, thread_id)
        return _thread_from_row(row) if row is not None else None

    def find_thread_by_goal(self, *, owner_user_id: str, goal_id: str) -> ThreadRecord | None:
        row = self._session.scalars(
            select(ClassroomThreadRow).where(
                ClassroomThreadRow.owner_user_id == owner_user_id,
                ClassroomThreadRow.goal_id == goal_id,
            )
        ).first()
        return _thread_from_row(row) if row is not None else None

    def lock_thread(self, thread_id: str) -> ThreadRecord | None:
        row = self._session.scalars(
            select(ClassroomThreadRow)
            .where(ClassroomThreadRow.id == thread_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).first()
        if row is not None:
            goal = self._session.scalar(
                select(LearningGoal)
                .where(
                    LearningGoal.id == row.goal_id,
                    LearningGoal.owner_user_id == row.owner_user_id,
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if goal is None:
                raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
            if goal.lifecycle_status != "active" or goal.migration_status != "ready":
                raise AppError(
                    code="STALE_FENCING",
                    message="Goal write fence is no longer active",
                    status_code=409,
                )
            if goal.goal_phase != "studying":
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Goal is not in the classroom learning phase",
                    status_code=422,
                )
        return _thread_from_row(row) if row is not None else None

    def save_thread(self, thread: ThreadRecord) -> None:
        self._touched_goal_ids.add(thread.goal_id)
        self._touched_thread_ids.add(thread.thread_id)
        row = self._session.get(ClassroomThreadRow, thread.thread_id)
        if row is None:
            self._created_goal_ids.add(thread.goal_id)
            row = ClassroomThreadRow(
                id=thread.thread_id,
                goal_id=thread.goal_id,
                owner_user_id=thread.owner_user_id,
                course_version_id=thread.curriculum_version,
                phase=_V2_THREAD_PHASE,
                current_node_id=_V2_THREAD_NODE,
                intensity=_V2_INTENSITY,
                dial=0.5,
                script_level=_V2_SCRIPT,
                same_level_attempt_count=0,
                help_pending_retest=False,
                schema_version=1,
            )
            self._session.add(row)
        else:
            if row.goal_id != thread.goal_id or row.owner_user_id != thread.owner_user_id:
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Classroom thread cannot be rebound to another goal",
                    status_code=422,
                )
            row.course_version_id = thread.curriculum_version
        row.business_version = thread.business_version
        row.active_run_id = thread.active_run_id
        row.event_head = thread.event_head

    def create_thread_if_absent(self, thread: ThreadRecord) -> ThreadRecord | None:
        assert_goal_writes_enabled()
        try:
            with self._session.begin_nested():
                self.save_thread(thread)
                self._session.flush()
        except IntegrityError:
            self._session.expire_all()
            self._touched_thread_ids.discard(thread.thread_id)
            self._created_goal_ids.discard(thread.goal_id)
        return self.find_thread_by_goal(
            owner_user_id=thread.owner_user_id, goal_id=thread.goal_id
        )

    # --- Run ---

    def get_run(self, run_id: str) -> RunRecord | None:
        row = self._session.get(AgentRunRow, run_id)
        return _run_from_row(row) if row is not None else None

    def lock_run(self, run_id: str) -> RunRecord | None:
        row = self._session.scalars(
            select(AgentRunRow)
            .where(AgentRunRow.id == run_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).first()
        return _run_from_row(row) if row is not None else None

    def find_run_by_idempotency(
        self, *, owner_user_id: str, idempotency_key: str
    ) -> RunRecord | None:
        stmt = select(AgentRunRow).where(
            AgentRunRow.owner_user_id == owner_user_id,
            AgentRunRow.idempotency_key == idempotency_key,
        )
        row = self._session.scalars(stmt).first()
        return _run_from_row(row) if row is not None else None

    def save_run(self, run: RunRecord) -> None:
        self._touched_thread_ids.add(run.thread_id)
        self._touched_run_ids.add(run.run_id)
        row = self._session.get(AgentRunRow, run.run_id)
        if row is None:
            row = AgentRunRow(id=run.run_id)
            self._session.add(row)
        row.thread_id = run.thread_id
        row.owner_user_id = run.owner_user_id
        row.intent = run.intent
        row.task_semantics = run.task_semantics
        row.status = run.status
        row.outcome = run.outcome
        row.original_task_completed = run.original_task_completed
        row.input_snapshot_ref = run.input_snapshot_ref
        row.context_refs = list(run.context_refs)
        row.fixed_input = dict(run.fixed_input)
        row.graph_version = (
            str(run.fixed_input.get("graph_version"))
            if run.fixed_input.get("graph_version") is not None
            else None
        )
        row.policy_version = (
            str(run.fixed_input.get("policy_version"))
            if run.fixed_input.get("policy_version") is not None
            else None
        )
        row.prompt_version = (
            str(run.fixed_input.get("prompt_version"))
            if run.fixed_input.get("prompt_version") is not None
            else None
        )
        row.active_attempt = run.active_attempt
        row.idempotency_key = run.idempotency_key
        row.request_hash = run.request_hash

    # --- Attempt ---

    def get_attempt(self, *, run_id: str, attempt_no: int) -> AttemptRecord | None:
        stmt = select(AgentAttemptRow).where(
            AgentAttemptRow.run_id == run_id,
            AgentAttemptRow.attempt_no == attempt_no,
        )
        row = self._session.scalars(stmt).first()
        return _attempt_from_row(row) if row is not None else None

    def save_attempt(self, attempt: AttemptRecord) -> None:
        self._touched_run_ids.add(attempt.run_id)
        stmt = select(AgentAttemptRow).where(
            AgentAttemptRow.run_id == attempt.run_id,
            AgentAttemptRow.attempt_no == attempt.attempt_no,
        )
        row = self._session.scalars(stmt).first()
        if row is None:
            row = AgentAttemptRow(id=attempt.attempt_id)
            self._session.add(row)
        row.run_id = attempt.run_id
        row.attempt_no = attempt.attempt_no
        row.status = attempt.status
        row.worker_id = attempt.worker_id
        row.lease_until = attempt.lease_until
        row.fencing_token = attempt.fencing_token
        row.graph_thread_id = attempt.graph_thread_id

    def get_job(self, run_id: str) -> RunJobRecord | None:
        row = self._session.get(ClassroomRunJobRow, run_id)
        return _job_from_row(row) if row is not None else None

    def lock_job(self, run_id: str) -> RunJobRecord | None:
        row = self._session.scalars(
            select(ClassroomRunJobRow)
            .where(ClassroomRunJobRow.run_id == run_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).first()
        return _job_from_row(row) if row is not None else None

    def save_job(self, job: RunJobRecord) -> None:
        self._touched_run_ids.add(job.run_id)
        row = self._session.get(ClassroomRunJobRow, job.run_id)
        if row is None:
            row = ClassroomRunJobRow(run_id=job.run_id)
            self._session.add(row)
        row.status = job.status
        row.worker_id = job.worker_id
        row.lease_until = job.lease_until
        row.fencing_token = job.fencing_token
        row.attempt_no = job.attempt_no
        row.side_effect_dispatched = job.side_effect_dispatched

    def list_claimable_jobs(self, *, limit: int = 10) -> list[RunJobRecord]:
        now = datetime.now(UTC)
        stmt = (
            select(ClassroomRunJobRow)
            .where(
                (ClassroomRunJobRow.status == "queued")
                | (
                    (ClassroomRunJobRow.status == "running")
                    & (ClassroomRunJobRow.lease_until < now)
                )
            )
            .order_by(ClassroomRunJobRow.created_at.asc(), ClassroomRunJobRow.run_id.asc())
            .limit(limit)
        )
        bind = self._session.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)
        return [_job_from_row(row) for row in self._session.scalars(stmt).all()]

    def append_outbox(self, *, event_id: str, run_id: str, event_type: str) -> None:
        self._touched_run_ids.add(run_id)
        self._session.add(ClassroomOutboxRow(id=event_id, run_id=run_id, event_type=event_type))

    def claim_sandbox_dispatch(
        self, *, worker_id: str, lease_seconds: int = 60
    ) -> SandboxDispatchOutboxRecord | None:
        assert_goal_writes_enabled()
        now = datetime.now(UTC)
        stmt = (
            select(ClassroomOutboxRow)
            .where(
                ClassroomOutboxRow.event_type == "sandbox.dispatch_requested",
                ClassroomOutboxRow.delivered_at.is_(None),
                (ClassroomOutboxRow.lease_until.is_(None))
                | (ClassroomOutboxRow.lease_until < now),
            )
            .order_by(ClassroomOutboxRow.created_at.asc(), ClassroomOutboxRow.id.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        row = self._session.scalars(stmt).first()
        if row is None:
            return None
        self._touched_run_ids.add(row.run_id)
        journal = self._session.get(ClassroomEventJournalRow, row.id)
        if journal is None:
            return None
        row.lease_owner = worker_id
        row.lease_until = now + timedelta(seconds=lease_seconds)
        row.attempts = int(row.attempts or 0) + 1
        return SandboxDispatchOutboxRecord(
            event_id=row.id,
            run_id=row.run_id,
            event_type=row.event_type,
            payload=dict(journal.payload or {}),
            attempts=int(row.attempts),
            lease_owner=worker_id,
            lease_until=_as_utc(row.lease_until),
            delivered_at=_as_utc(row.delivered_at),
        )

    def ack_sandbox_dispatch(
        self, *, event_id: str, worker_id: str, delivered: bool
    ) -> None:
        row = self._session.get(ClassroomOutboxRow, event_id)
        if row is None or row.lease_owner != worker_id:
            return
        self._touched_run_ids.add(row.run_id)
        row.lease_owner = None
        row.lease_until = None
        if delivered:
            row.delivered_at = datetime.now(UTC)

    def get_action(self, action_id: str) -> ActionRecord | None:
        row = self._session.get(AgentActionRow, action_id)
        return _action_from_row(row) if row is not None else None

    def lock_action(self, action_id: str) -> ActionRecord | None:
        row = self._session.scalars(
            select(AgentActionRow)
            .where(AgentActionRow.id == action_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).first()
        return _action_from_row(row) if row is not None else None

    def find_action_by_slot(self, *, run_id: str, semantic_slot: str) -> ActionRecord | None:
        row = self._session.scalars(
            select(AgentActionRow).where(
                AgentActionRow.run_id == run_id,
                AgentActionRow.semantic_slot == semantic_slot,
            )
        ).first()
        return _action_from_row(row) if row is not None else None

    def save_action(self, action: ActionRecord) -> None:
        self._touched_run_ids.add(action.run_id)
        row = self._session.get(AgentActionRow, action.action_id)
        if row is None:
            row = AgentActionRow(id=action.action_id)
            self._session.add(row)
        for name in (
            "run_id", "owner_user_id", "semantic_slot", "practice_id", "snapshot_id",
            "snapshot_hash", "parameter_hash", "resource_policy_version", "status", "version",
            "execution_token", "execution_audience", "execution_nonce", "execution_expires_at",
            "result_idempotency_key",
            "result_status", "result_payload", "result_received_at",
        ):
            value = getattr(action, name)
            if name == "result_payload":
                value = dict(value or {})
            setattr(row, name, value)

    def get_approval(self, approval_id: str) -> ApprovalRecord | None:
        row = self._session.get(AgentApprovalRow, approval_id)
        return _approval_from_row(row) if row is not None else None

    def find_approval_by_action(self, action_id: str) -> ApprovalRecord | None:
        row = self._session.scalars(
            select(AgentApprovalRow).where(AgentApprovalRow.action_id == action_id)
        ).first()
        return _approval_from_row(row) if row is not None else None

    def lock_approval(self, approval_id: str) -> ApprovalRecord | None:
        row = self._session.scalars(
            select(AgentApprovalRow)
            .where(AgentApprovalRow.id == approval_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).first()
        return _approval_from_row(row) if row is not None else None

    def save_approval(self, approval: ApprovalRecord) -> None:
        self._touched_run_ids.add(approval.run_id)
        row = self._session.get(AgentApprovalRow, approval.approval_id)
        if row is None:
            row = AgentApprovalRow(id=approval.approval_id)
            self._session.add(row)
        for name in (
            "action_id", "run_id", "owner_user_id", "actor_user_id", "snapshot_hash",
            "parameter_hash", "resource_policy_version", "business_version",
            "curriculum_version", "authorization_version", "expires_at", "status",
            "version", "decision_key", "decision", "consumed_at",
        ):
            setattr(row, name, getattr(approval, name))

    # --- Journal ---

    def next_journal_seq(self, thread_id: str) -> int:
        thread = self._session.get(ClassroomThreadRow, thread_id)
        head = int(thread.event_head) if thread is not None else 0
        max_seq = self._session.scalar(
            select(func.max(ClassroomEventJournalRow.seq)).where(
                ClassroomEventJournalRow.thread_id == thread_id
            )
        )
        if max_seq is not None:
            head = max(head, int(max_seq))
        return head + 1

    def append_journal(self, event: JournalEventRecord) -> None:
        self._touched_thread_ids.add(event.thread_id)
        row = ClassroomEventJournalRow(
            id=event.event_id,
            thread_id=event.thread_id,
            seq=event.seq,
            schema_version=event.schema_version,
            event_type=event.event_type,
            payload=dict(event.payload),
            run_id=event.run_id,
        )
        self._session.add(row)

    def list_queued_runs(self, *, limit: int = 10) -> list[RunRecord]:
        """Claim 用：PG 方言 ``FOR UPDATE SKIP LOCKED``；否则普通 SELECT。"""
        stmt = (
            select(AgentRunRow)
            .where(AgentRunRow.status == "queued")
            .order_by(AgentRunRow.id.asc())
            .limit(limit)
        )
        bind = self._session.get_bind()
        dialect = bind.dialect.name if bind is not None else ""
        if dialect == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)
        rows = list(self._session.scalars(stmt).all())
        return [_run_from_row(r) for r in rows]

    def list_journal(self, thread_id: str) -> list[JournalEventRecord]:
        stmt = (
            select(ClassroomEventJournalRow)
            .where(ClassroomEventJournalRow.thread_id == thread_id)
            .order_by(ClassroomEventJournalRow.seq.asc())
        )
        return [_journal_from_row(r) for r in self._session.scalars(stmt).all()]

    def list_journal_after(
        self, thread_id: str, *, after_seq: int, limit: int = 100
    ) -> list[JournalEventRecord]:
        stmt = (
            select(ClassroomEventJournalRow)
            .where(
                ClassroomEventJournalRow.thread_id == thread_id,
                ClassroomEventJournalRow.seq > after_seq,
            )
            .order_by(ClassroomEventJournalRow.seq.asc())
            .limit(limit)
        )
        return [_journal_from_row(r) for r in self._session.scalars(stmt).all()]

    def commit(self) -> None:
        if self._closed:
            return
        if not self._owns_session:
            self._assert_goal_writes_allowed()
            self._session.flush()
            return
        try:
            self._assert_goal_writes_allowed()
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        finally:
            self._session.close()
            self._closed = True

    def _assert_goal_writes_allowed(self) -> None:
        changed = self._session.new | self._session.dirty | self._session.deleted
        if changed:
            assert_goal_writes_enabled()
        thread_ids = set(self._touched_thread_ids)
        run_ids = set(self._touched_run_ids)
        pending_runs: dict[str, tuple[str, str]] = {}
        pending_threads: dict[str, tuple[str, str]] = {}

        for row in changed:
            if isinstance(row, ClassroomThreadRow):
                thread_ids.add(row.id)
                pending_threads[row.id] = (row.goal_id, row.owner_user_id)
            elif isinstance(row, AgentRunRow):
                thread_ids.add(row.thread_id)
                pending_runs[row.id] = (row.thread_id, row.owner_user_id)
            elif isinstance(row, ClassroomEventJournalRow):
                thread_ids.add(row.thread_id)
            elif isinstance(row, AgentAttemptRow):
                run_ids.add(row.run_id)
            elif isinstance(row, ClassroomRunJobRow):
                run_ids.add(row.run_id)
            elif isinstance(row, ClassroomOutboxRow):
                run_ids.add(row.run_id)
            elif isinstance(row, AgentActionRow):
                run_ids.add(row.run_id)
            elif isinstance(row, AgentApprovalRow):
                run_ids.add(row.run_id)

        expected_thread_owners: dict[str, str] = {}
        for run_id in run_ids:
            if not run_id:
                continue
            run_binding = pending_runs.get(run_id)
            if run_binding is None:
                run = self._session.get(AgentRunRow, run_id)
                run_binding = (
                    (run.thread_id, run.owner_user_id) if run is not None else None
                )
            if run_binding is None:
                job = self._session.get(ClassroomRunJobRow, run_id)
                if job is not None and job.status == "done":
                    continue
                raise AppError(
                    code="STALE_FENCING",
                    message="Run no longer belongs to an active goal",
                    status_code=409,
                )
            thread_id, run_owner = run_binding
            thread_ids.add(thread_id)
            existing_owner = expected_thread_owners.setdefault(thread_id, run_owner)
            if existing_owner != run_owner:
                raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)

        goal_ids = set(self._touched_goal_ids)
        expected_goal_owners: dict[str, str] = {}
        for thread_id in thread_ids:
            thread_binding = pending_threads.get(thread_id)
            if thread_binding is None:
                thread = self._session.get(ClassroomThreadRow, thread_id)
                thread_binding = (
                    (thread.goal_id, thread.owner_user_id) if thread is not None else None
                )
            if thread_binding is None:
                raise AppError(
                    code="STALE_FENCING",
                    message="Thread no longer belongs to an active goal",
                    status_code=409,
                )
            goal_id, thread_owner = thread_binding
            if expected_thread_owners.get(thread_id, thread_owner) != thread_owner:
                raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
            existing_owner = expected_goal_owners.setdefault(goal_id, thread_owner)
            if existing_owner != thread_owner:
                raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
            goal_ids.add(goal_id)

        for goal_id in sorted(goal_ids):
            goal = self._session.scalar(
                select(LearningGoal)
                .where(LearningGoal.id == goal_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if (
                goal is None
                or goal.lifecycle_status != "active"
                or goal.migration_status != "ready"
            ):
                raise AppError(
                    code="STALE_FENCING",
                    message="Goal write fence is no longer active",
                    status_code=409,
                )
            if goal.owner_user_id != expected_goal_owners.get(goal_id, goal.owner_user_id):
                raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
            if goal.goal_phase == "confirmed" and goal_id in self._created_goal_ids:
                continue
            if goal.goal_phase != "studying":
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Goal is not in the classroom learning phase",
                    status_code=422,
                )

    def rollback(self) -> None:
        if self._closed:
            return
        if not self._owns_session:
            self._session.rollback()
            return
        self._session.rollback()
        self._session.close()
        self._closed = True

    def __del__(self) -> None:
        if self._owns_session and not self._closed:
            try:
                self.rollback()
            except Exception:
                pass


def _thread_from_row(row: ClassroomThreadRow) -> ThreadRecord:
    return ThreadRecord(
        thread_id=row.id,
        owner_user_id=row.owner_user_id,
        goal_id=row.goal_id,
        curriculum_version=row.course_version_id,
        business_version=int(row.business_version or 0),
        active_run_id=row.active_run_id,
        event_head=int(row.event_head or 0),
    )


def _run_from_row(row: AgentRunRow) -> RunRecord:
    return RunRecord(
        run_id=row.id,
        thread_id=row.thread_id,
        owner_user_id=row.owner_user_id,
        intent=row.intent,
        status=row.status,
        task_semantics=row.task_semantics,
        outcome=row.outcome,
        original_task_completed=row.original_task_completed,
        input_snapshot_ref=row.input_snapshot_ref,
        context_refs=list(row.context_refs or []),
        fixed_input=dict(row.fixed_input or {}),
        active_attempt=int(row.active_attempt or 0),
        idempotency_key=row.idempotency_key,
        request_hash=row.request_hash,
    )


def _attempt_from_row(row: AgentAttemptRow) -> AttemptRecord:
    lease: datetime | None = _as_utc(row.lease_until)
    return AttemptRecord(
        attempt_id=row.id,
        run_id=row.run_id,
        attempt_no=int(row.attempt_no),
        status=row.status,
        worker_id=row.worker_id,
        lease_until=lease,
        fencing_token=int(row.fencing_token or 0),
        graph_thread_id=row.graph_thread_id,
    )


def _job_from_row(row: ClassroomRunJobRow) -> RunJobRecord:
    return RunJobRecord(
        run_id=row.run_id,
        status=row.status,
        worker_id=row.worker_id,
        lease_until=_as_utc(row.lease_until),
        fencing_token=int(row.fencing_token),
        attempt_no=int(row.attempt_no),
        side_effect_dispatched=bool(row.side_effect_dispatched),
    )


def _action_from_row(row: AgentActionRow) -> ActionRecord:
    return ActionRecord(
        action_id=row.id,
        run_id=row.run_id,
        owner_user_id=row.owner_user_id,
        semantic_slot=row.semantic_slot,
        practice_id=row.practice_id,
        snapshot_id=row.snapshot_id,
        snapshot_hash=row.snapshot_hash,
        parameter_hash=row.parameter_hash,
        resource_policy_version=row.resource_policy_version,
        status=row.status,
        version=int(row.version),
        execution_token=row.execution_token,
        execution_audience=row.execution_audience or "sandbox-worker",
        execution_nonce=row.execution_nonce,
        execution_expires_at=_as_utc(row.execution_expires_at),
        result_idempotency_key=row.result_idempotency_key,
        result_status=row.result_status,
        result_payload=dict(row.result_payload or {}),
        result_received_at=_as_utc(row.result_received_at),
    )


def _approval_from_row(row: AgentApprovalRow) -> ApprovalRecord:
    return ApprovalRecord(
        approval_id=row.id,
        action_id=row.action_id,
        run_id=row.run_id,
        owner_user_id=row.owner_user_id,
        actor_user_id=row.actor_user_id,
        snapshot_hash=row.snapshot_hash,
        parameter_hash=row.parameter_hash,
        resource_policy_version=row.resource_policy_version,
        business_version=int(row.business_version),
        curriculum_version=row.curriculum_version,
        authorization_version=row.authorization_version,
        expires_at=_required_utc(row.expires_at),
        status=row.status,
        version=int(row.version),
        decision_key=row.decision_key,
        decision=row.decision,
        consumed_at=_as_utc(row.consumed_at),
    )


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _required_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _journal_from_row(row: ClassroomEventJournalRow) -> JournalEventRecord:
    return JournalEventRecord(
        event_id=row.id,
        thread_id=row.thread_id,
        seq=int(row.seq),
        event_type=row.event_type,
        payload=dict(row.payload or {}),
        run_id=row.run_id,
        schema_version=int(row.schema_version or 1),
    )


def resolve_classroom_v2_store_factory(
    *,
    force_memory: bool = False,
) -> Any:
    """``DATABASE_URL`` + engine 就绪 → PG；否则 Memory。"""
    if force_memory:
        from app.modules.classroom.adapters.memory import get_memory_classroom_v2_store

        return get_memory_classroom_v2_store()

    from app.adapters.db.engine import get_session_factory
    from app.core.config import get_settings
    from app.modules.classroom.adapters.memory import get_memory_classroom_v2_store

    settings = get_settings()
    factory = get_session_factory()
    if settings.database_url and factory is not None:
        return PgClassroomV2Store(factory)

    return get_memory_classroom_v2_store()
