"""In-memory classroom ThreadStore + CheckpointStore (T4.1; Postgres later).

Not durable across process restarts — same lifecycle as GoalStore / ProfileStore.
**Not multi-instance safe**. Checkpoint is **not** a Learner Store: never write
mastery / profile / Goal.status here.

SSE (T4.3): durable events are appended first, then published to in-process
subscribers (ADR-008 事务后发). No Redis fan-out in this iteration.
"""

from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from app.domain.classroom.models import (
    CheckpointRecord,
    ClassroomThread,
    LearningEvent,
    assert_graph_state_safe,
    copy_checkpoint,
    copy_event,
    copy_thread,
)

IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60
SSE_SUBSCRIBER_QUEUE_SIZE = 256


@dataclass
class ClassroomIdempotencyRecord:
    owner_user_id: str
    key: str
    request_hash: str
    route: str
    resource_id: str
    response_status: int
    response_body: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)


class ThreadStore:
    """Process-local classroom_thread + learning_event + turn lease map."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._threads: dict[str, ClassroomThread] = {}
        self._by_goal: dict[str, str] = {}
        self._events: dict[str, LearningEvent] = {}
        self._in_flight: set[str] = set()
        self._idempotency: dict[tuple[str, str], ClassroomIdempotencyRecord] = {}
        self._subscribers: dict[str, list[queue.Queue[LearningEvent]]] = {}

    def put(self, thread: ClassroomThread) -> ClassroomThread:
        with self._lock:
            stored = copy_thread(thread)
            self._threads[thread.id] = stored
            self._by_goal[thread.goal_id] = thread.id
            return copy_thread(stored)

    def get(self, thread_id: str) -> ClassroomThread | None:
        with self._lock:
            thread = self._threads.get(thread_id)
            if thread is None:
                return None
            return copy_thread(thread)

    def get_by_goal(self, goal_id: str) -> ClassroomThread | None:
        with self._lock:
            thread_id = self._by_goal.get(goal_id)
            if thread_id is None:
                return None
            thread = self._threads.get(thread_id)
            if thread is None:
                return None
            return copy_thread(thread)

    def list_for_owner(self, owner_user_id: str) -> list[ClassroomThread]:
        with self._lock:
            return [
                copy_thread(t)
                for t in self._threads.values()
                if t.owner_user_id == owner_user_id
            ]

    def delete_for_user(self, owner_user_id: str) -> int:
        with self._lock:
            thread_ids = [
                tid
                for tid, t in self._threads.items()
                if t.owner_user_id == owner_user_id
            ]
            for tid in thread_ids:
                thread = self._threads.pop(tid)
                self._by_goal.pop(thread.goal_id, None)
                self._in_flight.discard(tid)
                self._subscribers.pop(tid, None)
                for eid in thread.event_ids:
                    self._events.pop(eid, None)
            idem_keys = [k for k in self._idempotency if k[0] == owner_user_id]
            for k in idem_keys:
                del self._idempotency[k]
            return len(thread_ids)

    def delete_for_goal(self, goal_id: str) -> int:
        with self._lock:
            thread_ids = [tid for tid, thread in self._threads.items() if thread.goal_id == goal_id]
            for tid in thread_ids:
                thread = self._threads.pop(tid)
                self._by_goal.pop(thread.goal_id, None)
                self._in_flight.discard(tid)
                self._subscribers.pop(tid, None)
                for event_id in thread.event_ids:
                    self._events.pop(event_id, None)
            return len(thread_ids)

    def append_event(self, event: LearningEvent) -> LearningEvent:
        """Persist event, then notify SSE subscribers (post-commit equivalent)."""
        with self._lock:
            stored_event = copy_event(event)
            self._events[event.id] = stored_event
            thread = self._threads.get(event.thread_id)
            if thread is not None:
                updated = copy_thread(thread)
                updated.event_ids = [*updated.event_ids, event.id]
                updated.updated_at = event.created_at
                self._threads[thread.id] = updated
            waiters = list(self._subscribers.get(event.thread_id, []))
        # Publish only after the write is visible (ADR-008).
        for waiter in waiters:
            try:
                waiter.put_nowait(copy_event(stored_event))
            except queue.Full:
                # Slow consumer: reconnect + Last-Event-ID will catch up.
                pass
        return copy_event(stored_event)

    def get_event(self, event_id: str) -> LearningEvent | None:
        with self._lock:
            event = self._events.get(event_id)
            if event is None:
                return None
            return copy_event(event)

    def list_events(self, thread_id: str, *, limit: int = 20) -> list[LearningEvent]:
        with self._lock:
            thread = self._threads.get(thread_id)
            if thread is None:
                return []
            ids = thread.event_ids[-limit:]
            out: list[LearningEvent] = []
            for eid in ids:
                event = self._events.get(eid)
                if event is None:
                    continue
                # Memory seq = 1-based index in full append order.
                seq = thread.event_ids.index(eid) + 1
                copied = copy_event(event)
                copied.seq = seq
                out.append(copied)
            return out

    def list_events_page(
        self,
        thread_id: str,
        *,
        limit: int = 200,
        before_seq: int | None = None,
    ) -> tuple[list[LearningEvent], bool]:
        """Return chronological events with seq; paginate by before_seq (exclusive)."""
        with self._lock:
            thread = self._threads.get(thread_id)
            if thread is None:
                return [], False
            indexed: list[LearningEvent] = []
            for i, eid in enumerate(thread.event_ids):
                event = self._events.get(eid)
                if event is None:
                    continue
                copied = copy_event(event)
                copied.seq = i + 1
                indexed.append(copied)
            if before_seq is not None:
                indexed = [e for e in indexed if (e.seq or 0) < before_seq]
            has_more = len(indexed) > limit
            page = indexed[-limit:] if limit > 0 else []
            # When paginating backward with before_seq, return the latest `limit`
            # events still before that cursor (ascending).
            return page, has_more

    def list_events_after(
        self, thread_id: str, after_event_id: str | None
    ) -> list[LearningEvent]:
        """Return events strictly after ``after_event_id`` (append order).

        Unknown / missing cursor → full replay from the start of the log.
        """
        with self._lock:
            thread = self._threads.get(thread_id)
            if thread is None:
                return []
            ids = thread.event_ids
            if after_event_id is None:
                start = 0
            elif after_event_id in ids:
                start = ids.index(after_event_id) + 1
            else:
                start = 0
            out: list[LearningEvent] = []
            for eid in ids[start:]:
                event = self._events.get(eid)
                if event is None:
                    continue
                copied = copy_event(event)
                copied.seq = ids.index(eid) + 1
                out.append(copied)
            return out

    def event_ids(self, thread_id: str) -> list[str]:
        with self._lock:
            thread = self._threads.get(thread_id)
            if thread is None:
                return []
            return list(thread.event_ids)

    def subscribe(self, thread_id: str) -> queue.Queue[LearningEvent]:
        """Register an in-process SSE waiter for durable events on this thread."""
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
        with self._lock:
            self._purge_expired_locked()
            record = self._idempotency.get((owner_user_id, key))
            if record is None:
                return None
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

    def put_idempotency(
        self, record: ClassroomIdempotencyRecord
    ) -> ClassroomIdempotencyRecord:
        with self._lock:
            self._purge_expired_locked()
            stored = ClassroomIdempotencyRecord(
                owner_user_id=record.owner_user_id,
                key=record.key,
                request_hash=record.request_hash,
                route=record.route,
                resource_id=record.resource_id,
                response_status=record.response_status,
                response_body=dict(record.response_body),
                created_at=record.created_at,
            )
            self._idempotency[(record.owner_user_id, record.key)] = stored
            return ClassroomIdempotencyRecord(
                owner_user_id=stored.owner_user_id,
                key=stored.key,
                request_hash=stored.request_hash,
                route=stored.route,
                resource_id=stored.resource_id,
                response_status=stored.response_status,
                response_body=dict(stored.response_body),
                created_at=stored.created_at,
            )

    def clear(self) -> None:
        with self._lock:
            self._threads.clear()
            self._by_goal.clear()
            self._events.clear()
            self._in_flight.clear()
            self._idempotency.clear()
            self._subscribers.clear()

    def _purge_expired_locked(self) -> None:
        now = time.time()
        expired = [
            k
            for k, rec in self._idempotency.items()
            if now - rec.created_at > IDEMPOTENCY_TTL_SECONDS
        ]
        for k in expired:
            del self._idempotency[k]


class MemoryCheckpointStore:
    """Process-local checkpoint map keyed by checkpoint_id (== checkpoint_ref)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: dict[str, CheckpointRecord] = {}

    def save(self, record: CheckpointRecord) -> CheckpointRecord:
        assert_graph_state_safe(record.graph_state)
        with self._lock:
            stored = copy_checkpoint(record)
            self._items[record.checkpoint_id] = stored
            return copy_checkpoint(stored)

    def get(self, checkpoint_id: str) -> CheckpointRecord | None:
        with self._lock:
            record = self._items.get(checkpoint_id)
            if record is None:
                return None
            return copy_checkpoint(record)

    def delete_for_thread_ids(self, thread_ids: set[str]) -> int:
        with self._lock:
            to_remove = [
                cid
                for cid, rec in self._items.items()
                if rec.thread_id in thread_ids
            ]
            for cid in to_remove:
                del self._items[cid]
            return len(to_remove)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


class MemoryMasteryStore:
    """Stub mastery store for GRAPH-08 assertions (T5 authority lands later)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._writes: list[dict[str, Any]] = []

    @property
    def write_count(self) -> int:
        with self._lock:
            return len(self._writes)

    def save_mastery(self, payload: dict[str, Any]) -> None:
        with self._lock:
            self._writes.append(dict(payload))

    def clear(self) -> None:
        with self._lock:
            self._writes.clear()


_thread_store: ThreadStore = ThreadStore()
_checkpoint_store: MemoryCheckpointStore = MemoryCheckpointStore()
_mastery_store = MemoryMasteryStore()
_classroom_store_backend: str = "memory"


def get_classroom_store_backend() -> str:
    return _classroom_store_backend


def init_classroom_stores(*, database_url: str | None) -> tuple[ThreadStore, MemoryCheckpointStore]:
    """Swap thread + checkpoint to Postgres when DATABASE_URL is wired."""
    global _thread_store, _checkpoint_store, _classroom_store_backend
    from app.adapters.db.engine import get_session_factory
    from app.adapters.db.pg_stores import (
        SqlAlchemyCheckpointStore,
        SqlAlchemyThreadStore,
    )

    if database_url and get_session_factory() is not None:
        _thread_store = SqlAlchemyThreadStore()  # type: ignore[assignment]
        _checkpoint_store = SqlAlchemyCheckpointStore()  # type: ignore[assignment]
        _classroom_store_backend = "postgres"
        return _thread_store, _checkpoint_store
    if _classroom_store_backend != "memory":
        _thread_store = ThreadStore()
        _checkpoint_store = MemoryCheckpointStore()
    _classroom_store_backend = "memory"
    return _thread_store, _checkpoint_store


def get_thread_store() -> ThreadStore:
    return _thread_store


def get_checkpoint_store() -> MemoryCheckpointStore:
    return _checkpoint_store


def get_mastery_store() -> MemoryMasteryStore:
    return _mastery_store


def reset_classroom_stores_for_tests() -> tuple[
    ThreadStore, MemoryCheckpointStore, MemoryMasteryStore
]:
    global _thread_store, _checkpoint_store, _classroom_store_backend
    if _classroom_store_backend != "memory":
        _thread_store = ThreadStore()
        _checkpoint_store = MemoryCheckpointStore()
        _classroom_store_backend = "memory"
    _thread_store.clear()
    _checkpoint_store.clear()
    _mastery_store.clear()
    return _thread_store, _checkpoint_store, _mastery_store
