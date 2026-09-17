"""Practice session + sandbox run store (T5.1 mock results; T6 isolation later)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any


def utc_now() -> datetime:
    return datetime.now(UTC)


IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60


@dataclass
class PracticeSession:
    id: str
    user_id: str
    title: str
    goal_id: str | None = None
    node_id: str | None = None
    thread_id: str | None = None
    language: str | None = None
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "goal_id": self.goal_id,
            "node_id": self.node_id,
            "thread_id": self.thread_id,
            "title": self.title,
            "language": self.language,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class SandboxRunRecord:
    id: str
    practice_id: str
    user_id: str
    status: str  # succeeded | failed
    verdict: dict[str, Any]
    event_type: str
    evidence_candidate_id: str | None = None
    goal_id: str | None = None
    node_id: str | None = None
    thread_id: str | None = None
    result_json: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "practice_id": self.practice_id,
            "user_id": self.user_id,
            "status": self.status,
            "verdict": dict(self.verdict),
            "event_type": self.event_type,
            "evidence_candidate_id": self.evidence_candidate_id,
            "goal_id": self.goal_id,
            "node_id": self.node_id,
            "thread_id": self.thread_id,
            "result_json": dict(self.result_json),
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class PracticeIdempotencyRecord:
    owner_user_id: str
    key: str
    request_hash: str
    route: str
    resource_id: str
    response_status: int
    response_body: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)


class PracticeStore:
    """Process-local practice_session + sandbox_run (not multi-instance)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, PracticeSession] = {}
        self._runs: dict[str, SandboxRunRecord] = {}
        self._runs_by_practice: dict[str, list[str]] = {}
        self._events: list[dict[str, Any]] = []
        self._idempotency: dict[tuple[str, str], PracticeIdempotencyRecord] = {}

    def put_session(self, session: PracticeSession) -> PracticeSession:
        with self._lock:
            stored = replace(session)
            self._sessions[session.id] = stored
            return replace(stored)

    def get_session(self, practice_id: str) -> PracticeSession | None:
        with self._lock:
            item = self._sessions.get(practice_id)
            return replace(item) if item is not None else None

    def put_run(self, run: SandboxRunRecord) -> SandboxRunRecord:
        with self._lock:
            stored = replace(run, verdict=dict(run.verdict), result_json=dict(run.result_json))
            self._runs[run.id] = stored
            bucket = self._runs_by_practice.setdefault(run.practice_id, [])
            if run.id not in bucket:
                bucket.append(run.id)
            return replace(
                stored,
                verdict=dict(stored.verdict),
                result_json=dict(stored.result_json),
            )

    def get_run(self, run_id: str) -> SandboxRunRecord | None:
        with self._lock:
            item = self._runs.get(run_id)
            if item is None:
                return None
            return replace(
                item,
                verdict=dict(item.verdict),
                result_json=dict(item.result_json),
            )

    def append_event(self, event: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            stored = dict(event)
            self._events.append(stored)
            return dict(stored)

    def list_events(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(e) for e in self._events]

    def get_idempotency(
        self, owner_user_id: str, key: str
    ) -> PracticeIdempotencyRecord | None:
        with self._lock:
            self._purge_idempotency_locked()
            rec = self._idempotency.get((owner_user_id, key))
            if rec is None:
                return None
            return PracticeIdempotencyRecord(
                owner_user_id=rec.owner_user_id,
                key=rec.key,
                request_hash=rec.request_hash,
                route=rec.route,
                resource_id=rec.resource_id,
                response_status=rec.response_status,
                response_body=dict(rec.response_body),
                created_at=rec.created_at,
            )

    def put_idempotency(self, record: PracticeIdempotencyRecord) -> None:
        with self._lock:
            self._idempotency[(record.owner_user_id, record.key)] = (
                PracticeIdempotencyRecord(
                    owner_user_id=record.owner_user_id,
                    key=record.key,
                    request_hash=record.request_hash,
                    route=record.route,
                    resource_id=record.resource_id,
                    response_status=record.response_status,
                    response_body=dict(record.response_body),
                    created_at=record.created_at,
                )
            )

    def _purge_idempotency_locked(self) -> None:
        now = time.time()
        expired = [
            k
            for k, v in self._idempotency.items()
            if now - v.created_at > IDEMPOTENCY_TTL_SECONDS
        ]
        for k in expired:
            del self._idempotency[k]

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()
            self._runs.clear()
            self._runs_by_practice.clear()
            self._events.clear()
            self._idempotency.clear()


_practice_store = PracticeStore()


def get_practice_store() -> PracticeStore:
    return _practice_store


def reset_practice_store_for_tests(
    store: PracticeStore | None = None,
) -> PracticeStore:
    global _practice_store
    if store is not None:
        _practice_store = store
    else:
        _practice_store.clear()
    return _practice_store
