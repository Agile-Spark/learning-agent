"""In-memory project stages + outbox (T7.1; Postgres later).

Transaction order (01 §7.4 style, process-local):
stage pass → outbox project_stage.completed → badge awards → badge.awarded →
commit → publish → readable GET.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any, cast

from app.domain.project.models import (
    GoalProjectRecord,
    ProjectOutboxEvent,
    ProjectStageRecord,
)

IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60


@dataclass
class ProjectIdempotencyRecord:
    owner_user_id: str
    key: str
    request_hash: str
    route: str
    goal_id: str
    stage_id: str
    response_status: int
    response_body: dict[str, Any]
    created_at: float = field(default_factory=time.time)


class ProjectStore:
    """Process-local goal projects, stages, idempotency, outbox."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._projects: dict[str, GoalProjectRecord] = {}  # by goal_id
        self._stages: dict[str, ProjectStageRecord] = {}
        self._stages_by_goal: dict[str, list[str]] = {}
        self._idempotency: dict[tuple[str, str], ProjectIdempotencyRecord] = {}
        self._outbox: dict[str, ProjectOutboxEvent] = {}
        self._outbox_order: list[str] = []
        self._published: list[ProjectOutboxEvent] = []
        self._tx_lock = threading.Lock()

    def get_project_by_goal(self, goal_id: str) -> GoalProjectRecord | None:
        with self._lock:
            item = self._projects.get(goal_id)
            return replace(item) if item is not None else None

    def put_project(self, project: GoalProjectRecord) -> GoalProjectRecord:
        with self._lock:
            stored = replace(project)
            self._projects[project.goal_id] = stored
            return replace(stored)

    def get_stage(self, stage_id: str) -> ProjectStageRecord | None:
        with self._lock:
            item = self._stages.get(stage_id)
            return replace(item) if item is not None else None

    def put_stage(self, stage: ProjectStageRecord) -> ProjectStageRecord:
        with self._lock:
            stored = replace(
                stage,
                checklist=dict(stage.checklist),
                artifact_refs=tuple(stage.artifact_refs),
                required_checklist=tuple(stage.required_checklist),
                last_reason_codes=tuple(stage.last_reason_codes),
            )
            self._stages[stage.id] = stored
            goal_stages = self._stages_by_goal.setdefault(stage.goal_id, [])
            if stage.id not in goal_stages:
                goal_stages.append(stage.id)
            return replace(
                stored,
                checklist=dict(stored.checklist),
            )

    def list_stages_for_goal(self, goal_id: str) -> list[ProjectStageRecord]:
        with self._lock:
            ids = list(self._stages_by_goal.get(goal_id, []))
            stages = [
                replace(self._stages[sid], checklist=dict(self._stages[sid].checklist))
                for sid in ids
                if sid in self._stages
            ]
        stages.sort(key=lambda s: (s.order, s.id))
        return stages

    def delete_for_user(self, owner_user_id: str) -> int:
        with self._lock:
            goal_ids = [
                gid for gid, p in self._projects.items() if p.owner_user_id == owner_user_id
            ]
            for gid in goal_ids:
                self._projects.pop(gid, None)
                stage_ids = list(self._stages_by_goal.pop(gid, []))
                for sid in stage_ids:
                    self._stages.pop(sid, None)
            # Stages that might reference owner without project row
            orphan_stages = [
                sid for sid, s in self._stages.items() if s.owner_user_id == owner_user_id
            ]
            for sid in orphan_stages:
                stage = self._stages.pop(sid)
                bucket = self._stages_by_goal.get(stage.goal_id)
                if bucket and sid in bucket:
                    bucket.remove(sid)
            idem_keys = [k for k in self._idempotency if k[0] == owner_user_id]
            for k in idem_keys:
                del self._idempotency[k]
            return len(goal_ids)

    def delete_for_goal(self, goal_id: str) -> bool:
        with self._lock:
            self._projects.pop(goal_id, None)
            stage_ids = list(self._stages_by_goal.pop(goal_id, []))
            for stage_id in stage_ids:
                self._stages.pop(stage_id, None)
            return bool(stage_ids)

    def get_idempotency(self, owner_user_id: str, key: str) -> ProjectIdempotencyRecord | None:
        with self._lock:
            self._purge_expired_locked()
            record = self._idempotency.get((owner_user_id, key))
            if record is None:
                return None
            return ProjectIdempotencyRecord(
                owner_user_id=record.owner_user_id,
                key=record.key,
                request_hash=record.request_hash,
                route=record.route,
                goal_id=record.goal_id,
                stage_id=record.stage_id,
                response_status=record.response_status,
                response_body=dict(record.response_body),
                created_at=record.created_at,
            )

    def put_idempotency(self, record: ProjectIdempotencyRecord) -> ProjectIdempotencyRecord:
        with self._lock:
            self._purge_expired_locked()
            stored = ProjectIdempotencyRecord(
                owner_user_id=record.owner_user_id,
                key=record.key,
                request_hash=record.request_hash,
                route=record.route,
                goal_id=record.goal_id,
                stage_id=record.stage_id,
                response_status=record.response_status,
                response_body=dict(record.response_body),
                created_at=record.created_at,
            )
            self._idempotency[(record.owner_user_id, record.key)] = stored
            return ProjectIdempotencyRecord(
                owner_user_id=stored.owner_user_id,
                key=stored.key,
                request_hash=stored.request_hash,
                route=stored.route,
                goal_id=stored.goal_id,
                stage_id=stored.stage_id,
                response_status=stored.response_status,
                response_body=dict(stored.response_body),
                created_at=stored.created_at,
            )

    def append_outbox_pending(self, event: ProjectOutboxEvent) -> ProjectOutboxEvent:
        with self._lock:
            stored = replace(event, committed=False, published=False)
            self._outbox[event.id] = stored
            self._outbox_order.append(event.id)
            return replace(stored)

    def commit_outbox(self, event_id: str) -> ProjectOutboxEvent:
        with self._lock:
            event = self._outbox.get(event_id)
            if event is None:
                raise KeyError(event_id)
            stored = replace(event, committed=True)
            self._outbox[event_id] = stored
            return replace(stored)

    def publish_outbox(self, event_id: str) -> ProjectOutboxEvent:
        with self._lock:
            event = self._outbox.get(event_id)
            if event is None:
                raise KeyError(event_id)
            if not event.committed:
                raise RuntimeError(
                    f"refuse publish of uncommitted project outbox event id={event_id}"
                )
            stored = replace(event, published=True)
            self._outbox[event_id] = stored
            self._published.append(replace(stored))
            return replace(stored)

    def list_published_outbox(self) -> list[ProjectOutboxEvent]:
        with self._lock:
            return [replace(e) for e in self._published]

    def list_all_outbox(self) -> list[ProjectOutboxEvent]:
        with self._lock:
            return [replace(self._outbox[eid]) for eid in self._outbox_order]

    def _purge_expired_locked(self) -> None:
        now = time.time()
        expired = [
            k
            for k, rec in self._idempotency.items()
            if now - rec.created_at > IDEMPOTENCY_TTL_SECONDS
        ]
        for k in expired:
            del self._idempotency[k]

    def clear(self) -> None:
        with self._lock:
            self._projects.clear()
            self._stages.clear()
            self._stages_by_goal.clear()
            self._idempotency.clear()
            self._outbox.clear()
            self._outbox_order.clear()
            self._published.clear()


_project_store = ProjectStore()


def get_project_store() -> ProjectStore:
    # Select the durable adapter after the DB engine has been initialized.  The
    # import remains lazy so memory-only tests keep the lightweight store.
    global _project_store
    from app.adapters.db.engine import get_session_factory
    from app.adapters.db.pg_project import SqlAlchemyProjectStore

    if get_session_factory() is not None and not isinstance(_project_store, SqlAlchemyProjectStore):
        _project_store = SqlAlchemyProjectStore()
    elif get_session_factory() is None and isinstance(_project_store, SqlAlchemyProjectStore):
        _project_store = ProjectStore()
    return _project_store


def reset_project_store_for_tests(store: ProjectStore | None = None) -> ProjectStore:
    global _project_store
    if store is not None:
        _project_store = store
    elif getattr(_project_store, "durable_transactions", False):
        _project_store = ProjectStore()
    else:
        _project_store.clear()
    return _project_store


def run_in_project_transaction[T](
    store: ProjectStore, fn: Callable[[], T], *, goal: Any | None = None
) -> T:
    durable = getattr(store, "run_transaction", None)
    if durable is not None and goal is not None:
        return cast(T, durable(goal, fn))
    with store._tx_lock:
        return fn()
