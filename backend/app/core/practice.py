"""Practice session + code_snapshot + sandbox_run store (T6.2 mock sandbox).

Process-local only (not multi-instance). Real object storage / worker → T6.1.
"""

from __future__ import annotations

import base64
import threading
import time
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any


def utc_now() -> datetime:
    return datetime.now(UTC)


IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60

# sandbox_run status machine (T6.2)
RUN_STATUS_QUEUED = "queued"
RUN_STATUS_RUNNING = "running"
RUN_STATUS_SUCCEEDED = "succeeded"
RUN_STATUS_FAILED = "failed"
RUN_STATUS_TIMEOUT = "timeout"
RUN_STATUS_UNKNOWN = "unknown"

RUN_TERMINAL_STATUSES = frozenset(
    {
        RUN_STATUS_SUCCEEDED,
        RUN_STATUS_FAILED,
        RUN_STATUS_TIMEOUT,
        RUN_STATUS_UNKNOWN,
    }
)


@dataclass
class PracticeSession:
    id: str
    user_id: str
    title: str
    goal_id: str | None = None
    node_id: str | None = None
    thread_id: str | None = None
    language: str | None = None
    latest_snapshot_id: str | None = None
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
            "latest_snapshot_id": self.latest_snapshot_id,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class CodeSnapshot:
    """Immutable code snapshot (content held in-process; not real object storage)."""

    id: str
    practice_id: str
    user_id: str
    object_key: str
    checksum: str
    language: str
    content: str
    created_at: datetime = field(default_factory=utc_now)

    def to_dict(self, *, include_content: bool = False) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.id,
            "practice_id": self.practice_id,
            "user_id": self.user_id,
            "object_key": self.object_key,
            "checksum": self.checksum,
            "language": self.language,
            "created_at": self.created_at.isoformat(),
        }
        if include_content:
            payload["content"] = self.content
        return payload


@dataclass
class SandboxRunRecord:
    id: str
    practice_id: str
    user_id: str
    status: str
    verdict: dict[str, Any] = field(default_factory=dict)
    event_type: str | None = None
    evidence_candidate_id: str | None = None
    goal_id: str | None = None
    node_id: str | None = None
    thread_id: str | None = None
    snapshot_id: str | None = None
    result_json: dict[str, Any] = field(default_factory=dict)
    quota_units: int = 1
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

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
            "snapshot_id": self.snapshot_id,
            "result_json": dict(self.result_json),
            "quota_units": self.quota_units,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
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


def encode_practice_cursor(created_at: datetime, practice_id: str) -> str:
    raw = f"{created_at.isoformat()}|{practice_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def decode_practice_cursor(cursor: str) -> tuple[datetime, str] | None:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        ts_str, practice_id = raw.split("|", 1)
        return datetime.fromisoformat(ts_str), practice_id
    except (ValueError, UnicodeError):
        return None


class PracticeStore:
    """Process-local practice_session + code_snapshot + sandbox_run."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, PracticeSession] = {}
        self._sessions_by_user: dict[str, list[str]] = {}
        self._snapshots: dict[str, CodeSnapshot] = {}
        self._runs: dict[str, SandboxRunRecord] = {}
        self._runs_by_practice: dict[str, list[str]] = {}
        self._events: list[dict[str, Any]] = []
        self._idempotency: dict[tuple[str, str], PracticeIdempotencyRecord] = {}

    def put_session(self, session: PracticeSession) -> PracticeSession:
        with self._lock:
            stored = replace(session)
            self._sessions[session.id] = stored
            bucket = self._sessions_by_user.setdefault(session.user_id, [])
            if session.id not in bucket:
                bucket.append(session.id)
            return replace(stored)

    def get_session(self, practice_id: str) -> PracticeSession | None:
        with self._lock:
            item = self._sessions.get(practice_id)
            return replace(item) if item is not None else None

    def list_sessions_for_user(
        self,
        user_id: str,
        *,
        limit: int = 20,
        cursor: str | None = None,
    ) -> tuple[list[PracticeSession], str | None]:
        with self._lock:
            ids = list(self._sessions_by_user.get(user_id, []))
            items = [
                replace(self._sessions[i]) for i in ids if i in self._sessions
            ]
            # Newest first
            items.sort(key=lambda s: (s.created_at, s.id), reverse=True)

            start = 0
            if cursor:
                decoded = decode_practice_cursor(cursor)
                if decoded is None:
                    return [], None
                cursor_ts, cursor_id = decoded
                start = len(items)
                for idx, session in enumerate(items):
                    if session.created_at == cursor_ts and session.id == cursor_id:
                        start = idx + 1
                        break

            page = items[start : start + limit]
            next_cursor: str | None = None
            if start + limit < len(items) and page:
                last = page[-1]
                next_cursor = encode_practice_cursor(last.created_at, last.id)
            return page, next_cursor

    def put_snapshot(self, snapshot: CodeSnapshot) -> CodeSnapshot:
        with self._lock:
            existing = self._snapshots.get(snapshot.id)
            if existing is not None:
                if existing != snapshot:
                    raise ValueError("Code snapshot is immutable")
                return replace(existing)
            stored = replace(snapshot)
            self._snapshots[snapshot.id] = stored
            return replace(stored)

    def get_snapshot(self, snapshot_id: str) -> CodeSnapshot | None:
        with self._lock:
            item = self._snapshots.get(snapshot_id)
            return replace(item) if item is not None else None

    def list_snapshots_for_practice(self, practice_id: str) -> list[CodeSnapshot]:
        """All immutable snapshots for one practice, newest first."""
        with self._lock:
            items = [
                replace(item)
                for item in self._snapshots.values()
                if item.practice_id == practice_id
            ]
        items.sort(key=lambda snap: (snap.created_at, snap.id), reverse=True)
        return items

    def put_run(self, run: SandboxRunRecord) -> SandboxRunRecord:
        with self._lock:
            stored = replace(
                run,
                verdict=dict(run.verdict),
                result_json=dict(run.result_json),
            )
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

    def delete_for_user(self, user_id: str) -> int:
        """Remove sessions, snapshots, runs, and idempotency for a user."""
        with self._lock:
            session_ids = list(self._sessions_by_user.get(user_id, []))
            for sid in session_ids:
                self._sessions.pop(sid, None)
                run_ids = list(self._runs_by_practice.pop(sid, []))
                for rid in run_ids:
                    self._runs.pop(rid, None)
            # Snapshots owned by user
            snap_ids = [
                sid
                for sid, snap in self._snapshots.items()
                if snap.user_id == user_id
            ]
            for sid in snap_ids:
                del self._snapshots[sid]
            # Orphan runs keyed by practice already removed; also by user_id
            orphan_runs = [
                rid for rid, run in self._runs.items() if run.user_id == user_id
            ]
            for rid in orphan_runs:
                del self._runs[rid]
            self._sessions_by_user.pop(user_id, None)
            self._events = [
                e for e in self._events if e.get("user_id") != user_id
            ]
            idem_keys = [k for k in self._idempotency if k[0] == user_id]
            for k in idem_keys:
                del self._idempotency[k]
            return len(session_ids)

    def delete_for_goal(self, goal_id: str) -> int:
        with self._lock:
            session_ids = [
                sid for sid, session in self._sessions.items() if session.goal_id == goal_id
            ]
            for session_id in session_ids:
                self._sessions.pop(session_id, None)
                for run_id in self._runs_by_practice.pop(session_id, []):
                    self._runs.pop(run_id, None)
            snapshot_ids = [
                sid
                for sid, snapshot in self._snapshots.items()
                if snapshot.practice_id in session_ids
            ]
            for snapshot_id in snapshot_ids:
                del self._snapshots[snapshot_id]
            self._events = [event for event in self._events if event.get("goal_id") != goal_id]
            for user_id, keys in list(self._sessions_by_user.items()):
                self._sessions_by_user[user_id] = [sid for sid in keys if sid not in session_ids]
            return len(session_ids)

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
            self._sessions_by_user.clear()
            self._snapshots.clear()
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
