"""Classroom v2 PostgreSQL UoW（IMP-8a）。

``DATABASE_URL`` + session factory 就绪时由 factory 选用；pytest／无 DB 仍走 Memory。

Claim：PostgreSQL 方言对 ``agent_run`` 使用 ``FOR UPDATE SKIP LOCKED``；
SQLite／其他方言回退为普通 SELECT（测试骨架；生产须 PG）。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.db.models import ClassroomThreadRow
from app.modules.classroom.adapters.orm import (
    AgentAttemptRow,
    AgentRunRow,
    ClassroomEventJournalRow,
)
from app.modules.classroom.ports import (
    AttemptRecord,
    ClassroomV2UnitOfWork,
    JournalEventRecord,
    RunRecord,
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

    def reset(self) -> None:
        """测试辅助：无进程内缓存可清；保留接口与 Memory 对齐。"""
        return None


class _PgUoW:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._closed = False

    # --- Thread ---

    def get_thread(self, thread_id: str) -> ThreadRecord | None:
        row = self._session.get(ClassroomThreadRow, thread_id)
        return _thread_from_row(row) if row is not None else None

    def save_thread(self, thread: ThreadRecord) -> None:
        row = self._session.get(ClassroomThreadRow, thread.thread_id)
        if row is None:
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
            row.goal_id = thread.goal_id
            row.owner_user_id = thread.owner_user_id
            row.course_version_id = thread.curriculum_version
        row.business_version = thread.business_version
        row.active_run_id = thread.active_run_id
        row.event_head = thread.event_head

    # --- Run ---

    def get_run(self, run_id: str) -> RunRecord | None:
        row = self._session.get(AgentRunRow, run_id)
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
        try:
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        finally:
            self._session.close()
            self._closed = True

    def rollback(self) -> None:
        if self._closed:
            return
        self._session.rollback()
        self._session.close()
        self._closed = True

    def __del__(self) -> None:
        if not self._closed:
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
    lease: datetime | None = row.lease_until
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
