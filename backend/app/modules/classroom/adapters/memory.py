"""Classroom v2 内存 UoW（单测／无 DB）。"""

from __future__ import annotations

import threading
from copy import deepcopy
from dataclasses import dataclass, field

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


@dataclass
class _MemoryState:
    threads: dict[str, ThreadRecord] = field(default_factory=dict)
    runs: dict[str, RunRecord] = field(default_factory=dict)
    attempts: dict[tuple[str, int], AttemptRecord] = field(default_factory=dict)
    journal: dict[str, list[JournalEventRecord]] = field(default_factory=dict)
    idempotency: dict[tuple[str, str], str] = field(default_factory=dict)
    jobs: dict[str, RunJobRecord] = field(default_factory=dict)
    outbox: dict[str, SandboxDispatchOutboxRecord] = field(default_factory=dict)
    actions: dict[str, ActionRecord] = field(default_factory=dict)
    approvals: dict[str, ApprovalRecord] = field(default_factory=dict)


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
        self._jobs: dict[str, RunJobRecord] = {}
        self._outbox: dict[str, SandboxDispatchOutboxRecord] = {}
        self._actions: dict[str, ActionRecord] = {}
        self._approvals: dict[str, ApprovalRecord] = {}
        self._seq_bump: dict[str, int] = {}
        self._committed = False

    def get_thread(self, thread_id: str) -> ThreadRecord | None:
        if thread_id in self._threads:
            return deepcopy(self._threads[thread_id])
        with self._store._lock:
            row = self._store._state.threads.get(thread_id)
            return deepcopy(row) if row else None

    def find_thread_by_goal(self, *, owner_user_id: str, goal_id: str) -> ThreadRecord | None:
        with self._store._lock:
            for thread in (*self._threads.values(), *self._store._state.threads.values()):
                if thread.owner_user_id == owner_user_id and thread.goal_id == goal_id:
                    return deepcopy(thread)
        return None

    def lock_thread(self, thread_id: str) -> ThreadRecord | None:
        return self.get_thread(thread_id)

    def save_thread(self, thread: ThreadRecord) -> None:
        self._threads[thread.thread_id] = deepcopy(thread)

    def create_thread_if_absent(self, thread: ThreadRecord) -> ThreadRecord:
        existing = self.find_thread_by_goal(
            owner_user_id=thread.owner_user_id, goal_id=thread.goal_id
        )
        if existing is not None:
            return existing
        self.save_thread(thread)
        return thread

    def get_run(self, run_id: str) -> RunRecord | None:
        if run_id in self._runs:
            return deepcopy(self._runs[run_id])
        with self._store._lock:
            row = self._store._state.runs.get(run_id)
            return deepcopy(row) if row else None

    def lock_run(self, run_id: str) -> RunRecord | None:
        return self.get_run(run_id)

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

    def get_job(self, run_id: str) -> RunJobRecord | None:
        if run_id in self._jobs:
            return deepcopy(self._jobs[run_id])
        with self._store._lock:
            job = self._store._state.jobs.get(run_id)
            return deepcopy(job) if job else None

    def lock_job(self, run_id: str) -> RunJobRecord | None:
        return self.get_job(run_id)

    def save_job(self, job: RunJobRecord) -> None:
        self._jobs[job.run_id] = deepcopy(job)

    def list_claimable_jobs(self, *, limit: int = 10) -> list[RunJobRecord]:
        from datetime import UTC, datetime

        with self._store._lock:
            jobs = {key: deepcopy(job) for key, job in self._store._state.jobs.items()}
        jobs.update({key: deepcopy(job) for key, job in self._jobs.items()})
        now = datetime.now(UTC)
        return [
            job for job in jobs.values()
            if job.status == "queued" or (
                job.status == "running" and job.lease_until is not None and job.lease_until < now
            )
        ][:limit]

    def append_outbox(self, *, event_id: str, run_id: str, event_type: str) -> None:
        self._outbox[event_id] = SandboxDispatchOutboxRecord(
            event_id=event_id, run_id=run_id, event_type=event_type, payload={}
        )

    def claim_sandbox_dispatch(
        self, *, worker_id: str, lease_seconds: int = 60
    ) -> SandboxDispatchOutboxRecord | None:
        from datetime import UTC, datetime, timedelta

        now = datetime.now(UTC)
        with self._store._lock:
            for event_id in sorted(self._store._state.outbox):
                row = self._store._state.outbox[event_id]
                if row.event_type != "sandbox.dispatch_requested" or row.delivered_at:
                    continue
                if row.lease_until is not None and row.lease_until > now:
                    continue
                journal = next(
                    (
                        event
                        for events in self._store._state.journal.values()
                        for event in events
                        if event.event_id == event_id
                    ),
                    None,
                )
                if journal is None:
                    continue
                row.lease_owner = worker_id
                row.lease_until = now + timedelta(seconds=lease_seconds)
                row.attempts += 1
                claimed = deepcopy(row)
                claimed.payload = dict(journal.payload)
                return claimed
        return None

    def ack_sandbox_dispatch(
        self, *, event_id: str, worker_id: str, delivered: bool
    ) -> None:
        from datetime import UTC, datetime

        with self._store._lock:
            row = self._store._state.outbox.get(event_id)
            if row is None or row.lease_owner != worker_id:
                return
            row.lease_owner = None
            row.lease_until = None
            if delivered:
                row.delivered_at = datetime.now(UTC)

    def get_action(self, action_id: str) -> ActionRecord | None:
        if action_id in self._actions:
            return deepcopy(self._actions[action_id])
        with self._store._lock:
            return deepcopy(self._store._state.actions.get(action_id))

    def lock_action(self, action_id: str) -> ActionRecord | None:
        return self.get_action(action_id)

    def find_action_by_slot(self, *, run_id: str, semantic_slot: str) -> ActionRecord | None:
        with self._store._lock:
            actions = list(self._store._state.actions.values()) + list(self._actions.values())
        return next(
            (
                deepcopy(action)
                for action in actions
                if action.run_id == run_id and action.semantic_slot == semantic_slot
            ),
            None,
        )

    def save_action(self, action: ActionRecord) -> None:
        self._actions[action.action_id] = deepcopy(action)

    def get_approval(self, approval_id: str) -> ApprovalRecord | None:
        if approval_id in self._approvals:
            return deepcopy(self._approvals[approval_id])
        with self._store._lock:
            return deepcopy(self._store._state.approvals.get(approval_id))

    def find_approval_by_action(self, action_id: str) -> ApprovalRecord | None:
        with self._store._lock:
            approvals = list(self._store._state.approvals.values()) + list(self._approvals.values())
        return next(
            (deepcopy(approval) for approval in approvals if approval.action_id == action_id),
            None,
        )

    def lock_approval(self, approval_id: str) -> ApprovalRecord | None:
        return self.get_approval(approval_id)

    def save_approval(self, approval: ApprovalRecord) -> None:
        self._approvals[approval.approval_id] = deepcopy(approval)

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
            for run_id, job in self._jobs.items():
                self._store._state.jobs[run_id] = deepcopy(job)
            self._store._state.outbox.update(self._outbox)
            self._store._state.actions.update(deepcopy(self._actions))
            self._store._state.approvals.update(deepcopy(self._approvals))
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
        self._jobs.clear()
        self._outbox.clear()
        self._actions.clear()
        self._approvals.clear()
        self._seq_bump.clear()


_default_store: MemoryClassroomV2Store | None = None


def get_memory_classroom_v2_store() -> MemoryClassroomV2Store:
    global _default_store
    if _default_store is None:
        _default_store = MemoryClassroomV2Store()
    return _default_store


def reset_memory_classroom_v2_store() -> None:
    get_memory_classroom_v2_store().reset()
