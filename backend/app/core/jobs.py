"""In-process Job store — lease / visibility / idempotent execution_token (T6.1 MVP).

PostgreSQL-backed Job/Outbox is the eventual target (云舟规格); this module provides
a testable process-local equivalent with the same field semantics.
"""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any

JOB_TYPE_SANDBOX_EXECUTE = "sandbox.execute"
JOB_TYPE_PLAN_GENERATE = "plan.generate"

JOB_STATUS_PENDING = "pending"
JOB_STATUS_LEASED = "leased"
JOB_STATUS_RUNNING = "running"
JOB_STATUS_SUCCEEDED = "succeeded"
JOB_STATUS_FAILED = "failed"
JOB_STATUS_DEAD = "dead"

JOB_TERMINAL = frozenset(
    {JOB_STATUS_SUCCEEDED, JOB_STATUS_FAILED, JOB_STATUS_DEAD}
)


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_job_id() -> str:
    return f"job_{secrets.token_urlsafe(12)}"


def new_execution_token() -> str:
    return f"etok_{secrets.token_urlsafe(16)}"


@dataclass
class SandboxJobRecord:
    job_id: str
    job_type: str
    status: str
    execution_token: str
    payload: dict[str, Any]
    attempt: int = 0
    locked_until: datetime | None = None
    worker_id: str | None = None
    visible_after: datetime = field(default_factory=utc_now)
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
    last_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "job_type": self.job_type,
            "status": self.status,
            "execution_token": self.execution_token,
            "payload": dict(self.payload),
            "attempt": self.attempt,
            "locked_until": self.locked_until.isoformat() if self.locked_until else None,
            "worker_id": self.worker_id,
            "visible_after": self.visible_after.isoformat(),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "last_error": self.last_error,
        }


class InMemoryJobStore:
    """Thread-safe in-process queue with lease + visibility timeout."""

    def __init__(
        self,
        *,
        lease_ttl_seconds: int = 60,
        max_attempts: int = 3,
    ) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, SandboxJobRecord] = {}
        self._by_run_id: dict[str, str] = {}
        self._by_token: dict[str, str] = {}
        self.lease_ttl_seconds = lease_ttl_seconds
        self.max_attempts = max_attempts

    def enqueue_sandbox_execute(
        self,
        *,
        payload: dict[str, Any],
        execution_token: str | None = None,
    ) -> SandboxJobRecord:
        run_id = str(payload.get("run_id") or "")
        token = execution_token or new_execution_token()
        with self._lock:
            if run_id and run_id in self._by_run_id:
                existing = self._jobs[self._by_run_id[run_id]]
                return replace(existing, payload=dict(existing.payload))
            if token in self._by_token:
                existing = self._jobs[self._by_token[token]]
                return replace(existing, payload=dict(existing.payload))
            job = SandboxJobRecord(
                job_id=new_job_id(),
                job_type=JOB_TYPE_SANDBOX_EXECUTE,
                status=JOB_STATUS_PENDING,
                execution_token=token,
                payload=dict(payload),
            )
            self._jobs[job.job_id] = job
            if run_id:
                self._by_run_id[run_id] = job.job_id
            self._by_token[token] = job.job_id
            return replace(job, payload=dict(job.payload))

    def enqueue_typed(
        self,
        *,
        job_type: str,
        payload: dict[str, Any],
        execution_token: str | None = None,
    ) -> SandboxJobRecord:
        token = execution_token or new_execution_token()
        with self._lock:
            job = SandboxJobRecord(
                job_id=new_job_id(),
                job_type=job_type,
                status=JOB_STATUS_PENDING,
                execution_token=token,
                payload=dict(payload),
            )
            self._jobs[job.job_id] = job
            self._by_token[token] = job.job_id
            return replace(job, payload=dict(job.payload))

    def restore(self, job: SandboxJobRecord) -> None:
        """Rehydrate a previously persisted job without minting a new id."""
        with self._lock:
            stored = replace(job, payload=dict(job.payload))
            self._jobs[stored.job_id] = stored
            self._by_token[stored.execution_token] = stored.job_id
            run_id = str((stored.payload or {}).get("run_id") or "")
            if run_id:
                self._by_run_id[run_id] = stored.job_id

    def lease_next(
        self,
        *,
        worker_id: str,
        job_type: str = JOB_TYPE_SANDBOX_EXECUTE,
        now: datetime | None = None,
    ) -> SandboxJobRecord | None:
        ts = now or utc_now()
        with self._lock:
            self._reclaim_expired_locked(ts)
            candidates = [
                j
                for j in self._jobs.values()
                if j.job_type == job_type
                and j.status == JOB_STATUS_PENDING
                and j.visible_after <= ts
            ]
            candidates.sort(key=lambda j: (j.created_at, j.job_id))
            if not candidates:
                return None
            job = candidates[0]
            leased = replace(
                job,
                status=JOB_STATUS_LEASED,
                attempt=job.attempt + 1,
                worker_id=worker_id,
                locked_until=ts + timedelta(seconds=self.lease_ttl_seconds),
                updated_at=ts,
            )
            self._jobs[job.job_id] = leased
            return replace(leased, payload=dict(leased.payload))

    def mark_running(self, job_id: str, *, now: datetime | None = None) -> None:
        ts = now or utc_now()
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.status not in {
                JOB_STATUS_LEASED,
                JOB_STATUS_RUNNING,
            }:
                return
            self._jobs[job_id] = replace(
                job,
                status=JOB_STATUS_RUNNING,
                updated_at=ts,
                locked_until=ts + timedelta(seconds=self.lease_ttl_seconds),
            )

    def heartbeat(self, job_id: str, *, now: datetime | None = None) -> None:
        ts = now or utc_now()
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.status not in {
                JOB_STATUS_LEASED,
                JOB_STATUS_RUNNING,
            }:
                return
            self._jobs[job_id] = replace(
                job,
                locked_until=ts + timedelta(seconds=self.lease_ttl_seconds),
                updated_at=ts,
            )

    def complete(
        self,
        job_id: str,
        *,
        success: bool,
        error: str | None = None,
        now: datetime | None = None,
    ) -> SandboxJobRecord | None:
        ts = now or utc_now()
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if success:
                status = JOB_STATUS_SUCCEEDED
            elif job.attempt >= self.max_attempts:
                status = JOB_STATUS_DEAD
            else:
                # Retryable path: return to pending with backoff visibility.
                status = JOB_STATUS_PENDING
            if success or status == JOB_STATUS_DEAD or not self._is_retryable(error):
                if not success and status != JOB_STATUS_DEAD:
                    # Non-retryable business failure
                    status = JOB_STATUS_FAILED
                updated = replace(
                    job,
                    status=status,
                    worker_id=None,
                    locked_until=None,
                    last_error=error,
                    updated_at=ts,
                    visible_after=ts,
                )
            else:
                backoff = min(60, 2 ** job.attempt)
                updated = replace(
                    job,
                    status=JOB_STATUS_PENDING,
                    worker_id=None,
                    locked_until=None,
                    last_error=error,
                    updated_at=ts,
                    visible_after=ts + timedelta(seconds=backoff),
                )
            self._jobs[job_id] = updated
            return replace(updated, payload=dict(updated.payload))

    @staticmethod
    def _is_retryable(error: str | None) -> bool:
        if not error:
            return False
        lower = error.lower()
        if any(
            x in lower
            for x in ("language", "validation", "4xx", "forbidden", "quota")
        ):
            return False
        return any(x in lower for x in ("5xx", "timeout", "network", "unavailable"))

    def get(self, job_id: str) -> SandboxJobRecord | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return replace(job, payload=dict(job.payload)) if job else None

    def get_by_run_id(self, run_id: str) -> SandboxJobRecord | None:
        with self._lock:
            jid = self._by_run_id.get(run_id)
            if not jid:
                return None
            job = self._jobs.get(jid)
            return replace(job, payload=dict(job.payload)) if job else None

    def list_jobs(self) -> list[SandboxJobRecord]:
        with self._lock:
            return [
                replace(j, payload=dict(j.payload)) for j in self._jobs.values()
            ]

    def pending_count(self) -> int:
        with self._lock:
            return sum(
                1 for j in self._jobs.values() if j.status == JOB_STATUS_PENDING
            )

    def _reclaim_expired_locked(self, now: datetime) -> None:
        for jid, job in list(self._jobs.items()):
            if job.status not in {JOB_STATUS_LEASED, JOB_STATUS_RUNNING}:
                continue
            if job.locked_until is not None and job.locked_until < now:
                self._jobs[jid] = replace(
                    job,
                    status=JOB_STATUS_PENDING,
                    worker_id=None,
                    locked_until=None,
                    updated_at=now,
                    visible_after=now,
                    last_error="lease_expired",
                )

    def delete_for_user(self, user_id: str) -> int:
        with self._lock:
            doomed = [
                jid
                for jid, job in self._jobs.items()
                if str((job.payload or {}).get("owner_user_id") or "") == user_id
                or str((job.payload or {}).get("user_id") or "") == user_id
            ]
            for jid in doomed:
                job = self._jobs.pop(jid)
                self._by_token.pop(job.execution_token, None)
                run_id = str((job.payload or {}).get("run_id") or "")
                if run_id:
                    self._by_run_id.pop(run_id, None)
            return len(doomed)

    def clear(self) -> None:
        with self._lock:
            self._jobs.clear()
            self._by_run_id.clear()
            self._by_token.clear()


_job_store: InMemoryJobStore | None = None


def get_job_store() -> InMemoryJobStore:
    global _job_store
    if _job_store is None:
        from app.core.config import get_settings

        settings = get_settings()
        _job_store = InMemoryJobStore(
            lease_ttl_seconds=settings.sandbox_job_lease_ttl_seconds,
            max_attempts=settings.sandbox_job_max_attempts,
        )
    return _job_store


def reset_job_store_for_tests(store: InMemoryJobStore | None = None) -> InMemoryJobStore:
    global _job_store
    if store is not None:
        _job_store = store
    else:
        _job_store = InMemoryJobStore()
        # Ensure empty
        _job_store.clear()
    return _job_store


# Keep time import available for tests that monkeypatch clocks via module.
_ = time
