"""Postgres-backed profile / goal / classroom stores (MVP-5.1 T-BE-2)."""

from __future__ import annotations

import queue
import threading
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.adapters.db.engine import get_session_factory
from app.adapters.db.models import (
    ClassroomCheckpoint,
    ClassroomThreadRow,
    IdempotencyRecordRow,
    LearnerProfile,
    LearningEventRow,
    LearningGoal,
)
from app.core.classroom import (
    IDEMPOTENCY_TTL_SECONDS as CLASSROOM_IDEMPOTENCY_TTL,
)
from app.core.classroom import (
    SSE_SUBSCRIBER_QUEUE_SIZE,
    ClassroomIdempotencyRecord,
)
from app.core.goals import IDEMPOTENCY_TTL_SECONDS as GOAL_IDEMPOTENCY_TTL
from app.core.goals import IdempotencyRecord
from app.core.profiles import ProfileRecord
from app.domain.classroom.models import (
    CheckpointRecord,
    ClassroomThread,
    LearningEvent,
    assert_graph_state_safe,
    copy_checkpoint,
    copy_event,
    copy_thread,
)
from app.domain.classroom.status import ClassroomPhase
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalStatus


def _require_factory() -> Any:
    factory = get_session_factory()
    if factory is None:
        msg = "DATABASE_URL required for Postgres stores"
        raise RuntimeError(msg)
    return factory


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------


class SqlAlchemyProfileStore:
    def get(self, user_id: str) -> ProfileRecord | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(LearnerProfile, user_id)
            return _profile_from_row(row) if row else None
        finally:
            session.close()

    def get_or_empty(self, user_id: str) -> ProfileRecord:
        existing = self.get(user_id)
        return existing if existing is not None else ProfileRecord(user_id=user_id)

    def put(self, record: ProfileRecord) -> ProfileRecord:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(LearnerProfile, record.user_id)
            if row is None:
                row = LearnerProfile(user_id=record.user_id)
                session.add(row)
            row.role = record.role
            row.custom_label = record.custom_label
            row.tech_basics = dict(record.tech_basics)
            row.preferences = dict(record.preferences)
            row.socratic_dial_base = record.socratic_dial_base
            row.profile_version = record.profile_version
            row.profile_json = dict(record.profile_json)
            row.chat_turns = [dict(t) for t in record.chat_turns]
            session.commit()
            session.refresh(row)
            return _profile_from_row(row)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def delete_for_user(self, user_id: str) -> bool:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(LearnerProfile, user_id)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def clear(self) -> None:
        factory = _require_factory()
        session: Session = factory()
        try:
            session.execute(delete(LearnerProfile))
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


def _profile_from_row(row: LearnerProfile) -> ProfileRecord:
    return ProfileRecord(
        user_id=row.user_id,
        role=row.role,
        custom_label=row.custom_label,
        tech_basics=dict(row.tech_basics or {}),
        preferences=dict(row.preferences or {}),
        socratic_dial_base=row.socratic_dial_base,
        profile_version=int(row.profile_version or 0),
        profile_json=dict(row.profile_json or {}),
        chat_turns=[dict(t) for t in (row.chat_turns or [])],
    )


# ---------------------------------------------------------------------------
# Goals (+ goal-scoped idempotency via shared table)
# ---------------------------------------------------------------------------


class SqlAlchemyGoalStore:
    def put(self, goal: GoalEntity) -> GoalEntity:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(LearningGoal, goal.id)
            if row is None:
                row = LearningGoal(id=goal.id)
                session.add(row)
            row.owner_user_id = goal.owner_user_id
            row.raw_text = goal.raw_text
            row.status = (
                goal.status.value
                if isinstance(goal.status, GoalStatus)
                else str(goal.status)
            )
            row.course_version_id = goal.course_version_id
            row.parsed_fields = dict(goal.parsed_fields)
            row.plan_json = dict(goal.plan_json) if goal.plan_json is not None else None
            row.diagnostic_json = (
                dict(goal.diagnostic_json) if goal.diagnostic_json is not None else None
            )
            row.created_at = goal.created_at
            row.updated_at = goal.updated_at
            session.commit()
            session.refresh(row)
            return _goal_from_row(row)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get(self, goal_id: str) -> GoalEntity | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(LearningGoal, goal_id)
            return _goal_from_row(row) if row else None
        finally:
            session.close()

    def list_for_owner(self, owner_user_id: str) -> list[GoalEntity]:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(LearningGoal)
                .where(LearningGoal.owner_user_id == owner_user_id)
                .order_by(LearningGoal.created_at.desc())
            ).all()
            return [_goal_from_row(r) for r in rows]
        finally:
            session.close()

    def get_idempotency(
        self, owner_user_id: str, key: str
    ) -> IdempotencyRecord | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            _purge_idempotency(session, GOAL_IDEMPOTENCY_TTL)
            row = session.get(IdempotencyRecordRow, (owner_user_id, key))
            if row is None:
                return None
            return IdempotencyRecord(
                owner_user_id=row.owner_user_id,
                key=row.key,
                request_hash=row.request_hash,
                route=row.route,
                goal_id=row.resource_id or "",
                response_status=row.response_status,
                created_at=_as_utc(row.created_at).timestamp(),
            )
        finally:
            session.close()

    def put_idempotency(self, record: IdempotencyRecord) -> IdempotencyRecord:
        factory = _require_factory()
        session: Session = factory()
        try:
            _purge_idempotency(session, GOAL_IDEMPOTENCY_TTL)
            row = session.get(IdempotencyRecordRow, (record.owner_user_id, record.key))
            if row is None:
                row = IdempotencyRecordRow(
                    owner_user_id=record.owner_user_id,
                    key=record.key,
                )
                session.add(row)
            row.request_hash = record.request_hash
            row.route = record.route
            row.resource_id = record.goal_id
            row.response_status = record.response_status
            row.response_body = None
            row.created_at = datetime.fromtimestamp(record.created_at, tz=UTC)
            session.commit()
            return IdempotencyRecord(
                owner_user_id=record.owner_user_id,
                key=record.key,
                request_hash=record.request_hash,
                route=record.route,
                goal_id=record.goal_id,
                response_status=record.response_status,
                created_at=record.created_at,
            )
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def delete_for_user(self, owner_user_id: str) -> int:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(LearningGoal).where(LearningGoal.owner_user_id == owner_user_id)
            ).all()
            count = len(rows)
            goal_ids = [row.id for row in rows]
            for row in rows:
                session.delete(row)
            if goal_ids:
                session.execute(
                    delete(IdempotencyRecordRow).where(
                        IdempotencyRecordRow.owner_user_id == owner_user_id,
                        IdempotencyRecordRow.resource_id.in_(goal_ids),
                        ~IdempotencyRecordRow.route.like("%classroom%"),
                    )
                )
            session.commit()
            return count
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def clear(self) -> None:
        factory = _require_factory()
        session: Session = factory()
        try:
            session.execute(delete(LearningGoal))
            session.execute(
                delete(IdempotencyRecordRow).where(
                    IdempotencyRecordRow.route.like("%/goals%")
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


def _goal_from_row(row: LearningGoal) -> GoalEntity:
    return GoalEntity(
        id=row.id,
        owner_user_id=row.owner_user_id,
        raw_text=row.raw_text,
        status=GoalStatus(row.status),
        course_version_id=row.course_version_id,
        parsed_fields=dict(row.parsed_fields or {}),
        plan_json=dict(row.plan_json) if row.plan_json is not None else None,
        diagnostic_json=(
            dict(row.diagnostic_json) if row.diagnostic_json is not None else None
        ),
        created_at=_as_utc(row.created_at),
        updated_at=_as_utc(row.updated_at),
    )


def _purge_idempotency(session: Session, ttl_seconds: int) -> None:
    cutoff = datetime.now(UTC).timestamp() - ttl_seconds
    cutoff_dt = datetime.fromtimestamp(cutoff, tz=UTC)
    session.execute(
        delete(IdempotencyRecordRow).where(
            IdempotencyRecordRow.created_at < cutoff_dt
        )
    )


# ---------------------------------------------------------------------------
# Classroom thread / events / idempotency (SSE + turn lease stay process-local)
# ---------------------------------------------------------------------------


class SqlAlchemyThreadStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._in_flight: set[str] = set()
        self._subscribers: dict[str, list[queue.Queue[LearningEvent]]] = {}

    def put(self, thread: ClassroomThread) -> ClassroomThread:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(ClassroomThreadRow, thread.id)
            if row is None:
                row = ClassroomThreadRow(id=thread.id)
                session.add(row)
            _apply_thread_row(row, thread)
            session.commit()
            return self.get(thread.id) or copy_thread(thread)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get(self, thread_id: str) -> ClassroomThread | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(ClassroomThreadRow, thread_id)
            if row is None:
                return None
            event_ids = _event_ids_for_thread(session, thread_id)
            return _thread_from_row(row, event_ids)
        finally:
            session.close()

    def get_by_goal(self, goal_id: str) -> ClassroomThread | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.scalar(
                select(ClassroomThreadRow).where(ClassroomThreadRow.goal_id == goal_id)
            )
            if row is None:
                return None
            event_ids = _event_ids_for_thread(session, row.id)
            return _thread_from_row(row, event_ids)
        finally:
            session.close()

    def list_for_owner(self, owner_user_id: str) -> list[ClassroomThread]:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(ClassroomThreadRow).where(
                    ClassroomThreadRow.owner_user_id == owner_user_id
                )
            ).all()
            return [
                _thread_from_row(r, _event_ids_for_thread(session, r.id)) for r in rows
            ]
        finally:
            session.close()

    def delete_for_user(self, owner_user_id: str) -> int:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(ClassroomThreadRow).where(
                    ClassroomThreadRow.owner_user_id == owner_user_id
                )
            ).all()
            thread_ids = [r.id for r in rows]
            for tid in thread_ids:
                session.execute(
                    delete(LearningEventRow).where(LearningEventRow.thread_id == tid)
                )
                session.execute(
                    delete(ClassroomCheckpoint).where(
                        ClassroomCheckpoint.thread_id == tid
                    )
                )
                with self._lock:
                    self._in_flight.discard(tid)
                    self._subscribers.pop(tid, None)
            for row in rows:
                session.delete(row)
            session.execute(
                delete(IdempotencyRecordRow).where(
                    IdempotencyRecordRow.owner_user_id == owner_user_id,
                    IdempotencyRecordRow.route.like("%classroom%"),
                )
            )
            session.commit()
            return len(thread_ids)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def append_event(self, event: LearningEvent) -> LearningEvent:
        factory = _require_factory()
        session: Session = factory()
        try:
            max_seq = session.scalar(
                select(func.coalesce(func.max(LearningEventRow.seq), 0)).where(
                    LearningEventRow.thread_id == event.thread_id
                )
            )
            seq = int(max_seq or 0) + 1
            row = LearningEventRow(
                id=event.id,
                thread_id=event.thread_id,
                seq=seq,
                event_type=event.event_type,
                payload=dict(event.payload),
                created_at=event.created_at,
            )
            session.add(row)
            thread_row = session.get(ClassroomThreadRow, event.thread_id)
            if thread_row is not None:
                thread_row.updated_at = event.created_at
            session.commit()
            stored = LearningEvent(
                id=event.id,
                thread_id=event.thread_id,
                event_type=event.event_type,
                payload=dict(event.payload),
                created_at=_as_utc(event.created_at),
            )
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

        with self._lock:
            waiters = list(self._subscribers.get(event.thread_id, []))
        for waiter in waiters:
            try:
                waiter.put_nowait(copy_event(stored))
            except queue.Full:
                pass
        return copy_event(stored)

    def get_event(self, event_id: str) -> LearningEvent | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(LearningEventRow, event_id)
            return _event_from_row(row) if row else None
        finally:
            session.close()

    def list_events(self, thread_id: str, *, limit: int = 20) -> list[LearningEvent]:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(LearningEventRow)
                .where(LearningEventRow.thread_id == thread_id)
                .order_by(LearningEventRow.seq.desc())
                .limit(limit)
            ).all()
            rows = list(reversed(rows))
            return [_event_from_row(r) for r in rows]
        finally:
            session.close()

    def list_events_page(
        self,
        thread_id: str,
        *,
        limit: int = 200,
        before_seq: int | None = None,
    ) -> tuple[list[LearningEvent], bool]:
        factory = _require_factory()
        session: Session = factory()
        try:
            stmt = select(LearningEventRow).where(
                LearningEventRow.thread_id == thread_id
            )
            if before_seq is not None:
                stmt = stmt.where(LearningEventRow.seq < before_seq)
            stmt = stmt.order_by(LearningEventRow.seq.desc()).limit(limit + 1)
            rows = list(session.scalars(stmt).all())
            has_more = len(rows) > limit
            rows = list(reversed(rows[:limit]))
            return [_event_from_row(r) for r in rows], has_more
        finally:
            session.close()

    def list_events_after(
        self, thread_id: str, after_event_id: str | None
    ) -> list[LearningEvent]:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(LearningEventRow)
                .where(LearningEventRow.thread_id == thread_id)
                .order_by(LearningEventRow.seq.asc())
            ).all()
            if after_event_id is None:
                return [_event_from_row(r) for r in rows]
            start = 0
            for i, row in enumerate(rows):
                if row.id == after_event_id:
                    start = i + 1
                    break
            else:
                start = 0
            return [_event_from_row(r) for r in rows[start:]]
        finally:
            session.close()

    def event_ids(self, thread_id: str) -> list[str]:
        factory = _require_factory()
        session: Session = factory()
        try:
            return _event_ids_for_thread(session, thread_id)
        finally:
            session.close()

    def subscribe(self, thread_id: str) -> queue.Queue[LearningEvent]:
        waiter: queue.Queue[LearningEvent] = queue.Queue(
            maxsize=SSE_SUBSCRIBER_QUEUE_SIZE
        )
        with self._lock:
            self._subscribers.setdefault(thread_id, []).append(waiter)
        return waiter

    def unsubscribe(
        self, thread_id: str, waiter: queue.Queue[LearningEvent]
    ) -> None:
        with self._lock:
            waiters = self._subscribers.get(thread_id)
            if not waiters:
                return
            try:
                waiters.remove(waiter)
            except ValueError:
                return
            if not waiters:
                self._subscribers.pop(thread_id, None)

    def try_acquire_turn(self, thread_id: str) -> bool:
        with self._lock:
            if thread_id in self._in_flight:
                return False
            self._in_flight.add(thread_id)
            return True

    def release_turn(self, thread_id: str) -> None:
        with self._lock:
            self._in_flight.discard(thread_id)

    def get_idempotency(
        self, owner_user_id: str, key: str
    ) -> ClassroomIdempotencyRecord | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            _purge_idempotency(session, CLASSROOM_IDEMPOTENCY_TTL)
            row = session.get(IdempotencyRecordRow, (owner_user_id, key))
            if row is None:
                return None
            return ClassroomIdempotencyRecord(
                owner_user_id=row.owner_user_id,
                key=row.key,
                request_hash=row.request_hash,
                route=row.route,
                resource_id=row.resource_id or "",
                response_status=row.response_status,
                response_body=dict(row.response_body or {}),
                created_at=_as_utc(row.created_at).timestamp(),
            )
        finally:
            session.close()

    def put_idempotency(
        self, record: ClassroomIdempotencyRecord
    ) -> ClassroomIdempotencyRecord:
        factory = _require_factory()
        session: Session = factory()
        try:
            _purge_idempotency(session, CLASSROOM_IDEMPOTENCY_TTL)
            row = session.get(IdempotencyRecordRow, (record.owner_user_id, record.key))
            if row is None:
                row = IdempotencyRecordRow(
                    owner_user_id=record.owner_user_id,
                    key=record.key,
                )
                session.add(row)
            row.request_hash = record.request_hash
            row.route = record.route
            row.resource_id = record.resource_id
            row.response_status = record.response_status
            row.response_body = dict(record.response_body)
            row.created_at = datetime.fromtimestamp(record.created_at, tz=UTC)
            session.commit()
            return ClassroomIdempotencyRecord(
                owner_user_id=record.owner_user_id,
                key=record.key,
                request_hash=record.request_hash,
                route=record.route,
                resource_id=record.resource_id,
                response_status=record.response_status,
                response_body=dict(record.response_body),
                created_at=record.created_at,
            )
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def clear(self) -> None:
        factory = _require_factory()
        session: Session = factory()
        try:
            session.execute(delete(LearningEventRow))
            session.execute(delete(ClassroomThreadRow))
            session.execute(
                delete(IdempotencyRecordRow).where(
                    IdempotencyRecordRow.route.like("%classroom%")
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
        with self._lock:
            self._in_flight.clear()
            self._subscribers.clear()


def _event_ids_for_thread(session: Session, thread_id: str) -> list[str]:
    rows = session.scalars(
        select(LearningEventRow.id)
        .where(LearningEventRow.thread_id == thread_id)
        .order_by(LearningEventRow.seq.asc())
    ).all()
    return [str(r) for r in rows]


def _apply_thread_row(row: ClassroomThreadRow, thread: ClassroomThread) -> None:
    row.goal_id = thread.goal_id
    row.owner_user_id = thread.owner_user_id
    row.course_version_id = thread.course_version_id
    row.phase = (
        thread.phase.value
        if isinstance(thread.phase, ClassroomPhase)
        else str(thread.phase)
    )
    row.current_node_id = thread.current_node_id
    row.checkpoint_ref = thread.checkpoint_ref
    row.intensity = thread.intensity
    row.dial = float(thread.dial)
    row.script_level = thread.script_level
    row.same_level_attempt_count = int(thread.same_level_attempt_count)
    row.help_pending_retest = bool(thread.help_pending_retest)
    row.schema_version = int(thread.schema_version)
    row.created_at = thread.created_at
    row.updated_at = thread.updated_at


def _thread_from_row(
    row: ClassroomThreadRow, event_ids: list[str]
) -> ClassroomThread:
    return ClassroomThread(
        id=row.id,
        goal_id=row.goal_id,
        owner_user_id=row.owner_user_id,
        course_version_id=row.course_version_id,
        phase=ClassroomPhase(row.phase),
        current_node_id=row.current_node_id,
        checkpoint_ref=row.checkpoint_ref,
        intensity=row.intensity,
        dial=float(row.dial),
        script_level=row.script_level,
        same_level_attempt_count=int(row.same_level_attempt_count),
        help_pending_retest=bool(row.help_pending_retest),
        schema_version=int(row.schema_version),
        event_ids=list(event_ids),
        created_at=_as_utc(row.created_at),
        updated_at=_as_utc(row.updated_at),
    )


def _event_from_row(row: LearningEventRow) -> LearningEvent:
    return LearningEvent(
        id=row.id,
        thread_id=row.thread_id,
        event_type=row.event_type,
        payload=dict(row.payload or {}),
        created_at=_as_utc(row.created_at),
        seq=int(row.seq) if row.seq is not None else None,
    )


# ---------------------------------------------------------------------------
# Checkpoint
# ---------------------------------------------------------------------------


class SqlAlchemyCheckpointStore:
    def save(self, record: CheckpointRecord) -> CheckpointRecord:
        assert_graph_state_safe(record.graph_state)
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(ClassroomCheckpoint, record.checkpoint_id)
            if row is None:
                row = ClassroomCheckpoint(checkpoint_id=record.checkpoint_id)
                session.add(row)
            row.thread_id = record.thread_id
            row.schema_version = record.schema_version
            row.graph_state = dict(record.graph_state)
            row.parent_checkpoint_id = record.parent_checkpoint_id
            row.updated_at = record.updated_at
            session.commit()
            return copy_checkpoint(record)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get(self, checkpoint_id: str) -> CheckpointRecord | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(ClassroomCheckpoint, checkpoint_id)
            if row is None:
                return None
            return CheckpointRecord(
                checkpoint_id=row.checkpoint_id,
                thread_id=row.thread_id,
                schema_version=row.schema_version,
                graph_state=dict(row.graph_state or {}),
                updated_at=_as_utc(row.updated_at),
                parent_checkpoint_id=row.parent_checkpoint_id,
            )
        finally:
            session.close()

    def delete_for_thread_ids(self, thread_ids: set[str]) -> int:
        if not thread_ids:
            return 0
        factory = _require_factory()
        session: Session = factory()
        try:
            result = session.execute(
                delete(ClassroomCheckpoint).where(
                    ClassroomCheckpoint.thread_id.in_(thread_ids)
                )
            )
            session.commit()
            return int(getattr(result, "rowcount", 0) or 0)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def clear(self) -> None:
        factory = _require_factory()
        session: Session = factory()
        try:
            session.execute(delete(ClassroomCheckpoint))
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
