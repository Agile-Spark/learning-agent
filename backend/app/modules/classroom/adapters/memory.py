"""Classroom v2 内存 UoW（单测／无 DB）。"""

from __future__ import annotations

import threading
from copy import deepcopy
from dataclasses import dataclass, field

from app.modules.classroom.ports import (
    AttemptRecord,
    ClassroomV2UnitOfWork,
    JournalEventRecord,
    RunRecord,
    ThreadRecord,
)


@dataclass
class _MemoryState:
    threads: dict[str, ThreadRecord] = field(default_factory=dict)
    runs: dict[str, RunRecord] = field(default_factory=dict)
    attempts: dict[tuple[str, int], AttemptRecord] = field(default_factory=dict)
    journal: dict[str, list[JournalEventRecord]] = field(default_factory=dict)
    idempotency: dict[tuple[str, str], str] = field(default_factory=dict)


class MemoryClassroomV2Store:
    """进程内共享状态；每次 ``begin()`` 得到带脏写缓冲的 UoW。"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._state = _MemoryState()

    def reset(self) -> None:
        with self._lock:
            self._state = _MemoryState()

    def begin(self) -> ClassroomV2UnitOfWork:
        return _MemoryUoW(self)


class _MemoryUoW:
    def __init__(self, store: MemoryClassroomV2Store) -> None:
        self._store = store
        self._threads: dict[str, ThreadRecord] = {}
        self._runs: dict[str, RunRecord] = {}
        self._attempts: dict[tuple[str, int], AttemptRecord] = {}
        self._journal_appends: list[JournalEventRecord] = []
        self._idem: dict[tuple[str, str], str] = {}
        self._seq_bump: dict[str, int] = {}
        self._committed = False

    def get_thread(self, thread_id: str) -> ThreadRecord | None:
        if thread_id in self._threads:
            return deepcopy(self._threads[thread_id])
        with self._store._lock:
            row = self._store._state.threads.get(thread_id)
            return deepcopy(row) if row else None

    def save_thread(self, thread: ThreadRecord) -> None:
        self._threads[thread.thread_id] = deepcopy(thread)

    def get_run(self, run_id: str) -> RunRecord | None:
        if run_id in self._runs:
            return deepcopy(self._runs[run_id])
        with self._store._lock:
            row = self._store._state.runs.get(run_id)
            return deepcopy(row) if row else None

    def find_run_by_idempotency(
        self, *, owner_user_id: str, idempotency_key: str
    ) -> RunRecord | None:
        key = (owner_user_id, idempotency_key)
        if key in self._idem:
            return self.get_run(self._idem[key])
        with self._store._lock:
            run_id = self._store._state.idempotency.get(key)
            if not run_id:
                return None
            row = self._store._state.runs.get(run_id)
            return deepcopy(row) if row else None

    def save_run(self, run: RunRecord) -> None:
        self._runs[run.run_id] = deepcopy(run)
        if run.idempotency_key:
            self._idem[(run.owner_user_id, run.idempotency_key)] = run.run_id

    def get_attempt(self, *, run_id: str, attempt_no: int) -> AttemptRecord | None:
        key = (run_id, attempt_no)
        if key in self._attempts:
            return deepcopy(self._attempts[key])
        with self._store._lock:
            row = self._store._state.attempts.get(key)
            return deepcopy(row) if row else None

    def save_attempt(self, attempt: AttemptRecord) -> None:
        self._attempts[(attempt.run_id, attempt.attempt_no)] = deepcopy(attempt)

    def next_journal_seq(self, thread_id: str) -> int:
        if thread_id in self._seq_bump:
            self._seq_bump[thread_id] += 1
            return self._seq_bump[thread_id]
        thread = self.get_thread(thread_id)
        head = thread.event_head if thread else 0
        with self._store._lock:
            existing = self._store._state.journal.get(thread_id, [])
            if existing:
                head = max(head, max(e.seq for e in existing))
        nxt = head + 1
        self._seq_bump[thread_id] = nxt
        return nxt

    def append_journal(self, event: JournalEventRecord) -> None:
        self._journal_appends.append(deepcopy(event))
        self._seq_bump[event.thread_id] = event.seq

    def list_queued_runs(self, *, limit: int = 10) -> list[RunRecord]:
        with self._store._lock:
            queued = [
                deepcopy(r)
                for r in self._store._state.runs.values()
                if r.status == "queued"
            ]
        queued.sort(key=lambda r: r.run_id)
        for run in self._runs.values():
            if run.status == "queued":
                queued = [r for r in queued if r.run_id != run.run_id] + [deepcopy(run)]
            else:
                queued = [r for r in queued if r.run_id != run.run_id]
        return queued[:limit]

    def list_journal(self, thread_id: str) -> list[JournalEventRecord]:
        with self._store._lock:
            committed = [
                deepcopy(e) for e in self._store._state.journal.get(thread_id, [])
            ]
        pending = [deepcopy(e) for e in self._journal_appends if e.thread_id == thread_id]
        merged = {e.seq: e for e in committed}
        for e in pending:
            merged[e.seq] = e
        return [merged[k] for k in sorted(merged)]

    def list_journal_after(
        self, thread_id: str, *, after_seq: int, limit: int = 100
    ) -> list[JournalEventRecord]:
        events = [e for e in self.list_journal(thread_id) if e.seq > after_seq]
        return events[:limit]

    def commit(self) -> None:
        with self._store._lock:
            for tid, thread in self._threads.items():
                self._store._state.threads[tid] = deepcopy(thread)
            for rid, run in self._runs.items():
                self._store._state.runs[rid] = deepcopy(run)
            for attempt_key, attempt in self._attempts.items():
                self._store._state.attempts[attempt_key] = deepcopy(attempt)
            for idem_key, run_id in self._idem.items():
                self._store._state.idempotency[idem_key] = run_id
            for event in self._journal_appends:
                bucket = self._store._state.journal.setdefault(event.thread_id, [])
                if any(e.seq == event.seq for e in bucket):
                    raise RuntimeError(
                        f"journal seq collision thread={event.thread_id} seq={event.seq}"
                    )
                bucket.append(deepcopy(event))
                thread_row = self._store._state.threads.get(event.thread_id)
                if thread_row is not None:
                    thread_row.event_head = max(thread_row.event_head, event.seq)
        self._committed = True

    def rollback(self) -> None:
        self._threads.clear()
        self._runs.clear()
        self._attempts.clear()
        self._journal_appends.clear()
        self._idem.clear()
        self._seq_bump.clear()


_default_store: MemoryClassroomV2Store | None = None


def get_memory_classroom_v2_store() -> MemoryClassroomV2Store:
    global _default_store
    if _default_store is None:
        _default_store = MemoryClassroomV2Store()
    return _default_store


def reset_memory_classroom_v2_store() -> None:
    get_memory_classroom_v2_store().reset()
