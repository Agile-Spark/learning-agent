"""In-memory learning goal + idempotency store (T2.1–T2.3; Postgres later).

Not durable across process restarts — same lifecycle as ProfileStore / UserStore.
Isolation key: ``owner_user_id``. Idempotency records are scoped by
``(owner_user_id, idempotency_key)`` with a 24h TTL (architecture 02 §3.3).

Diagnostic session state lives on ``GoalEntity.diagnostic_json`` (pinned
``bank_ref=diagnostic_bank_v0_mock`` for T2.2).

Plan preview / lock state lives on ``GoalEntity.plan_json`` (pinned
``catalog_ref=course_catalog_v0_mock`` for T2.3). ``course_version_id`` on the
Goal column is written only on confirm (not on GET preview). This store does
**not** create ``classroom_thread`` records (T4).
"""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.core.errors import AppError
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalStatus

IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60


@dataclass
class IdempotencyRecord:
    """Stored first-response reference for a write idempotency key."""

    owner_user_id: str
    key: str
    request_hash: str
    route: str
    goal_id: str
    response_status: int
    created_at: float = field(default_factory=time.time)


@dataclass
class DeletionRequest:
    request_id: str
    owner_user_id: str
    goal_id: str
    key: str
    status: str = "processing"
    error_code: str | None = None
    created_at: float = field(default_factory=time.time)


def hash_request_body(body: dict[str, Any]) -> str:
    """Stable SHA-256 of canonical JSON (sorted keys)."""
    payload = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _copy_goal(goal: GoalEntity) -> GoalEntity:
    return GoalEntity(
        id=goal.id,
        owner_user_id=goal.owner_user_id,
        raw_text=goal.raw_text,
        status=goal.status,
        course_version_id=goal.course_version_id,
        parsed_fields=dict(goal.parsed_fields),
        plan_json=dict(goal.plan_json) if goal.plan_json is not None else None,
        diagnostic_json=(
            dict(goal.diagnostic_json) if goal.diagnostic_json is not None else None
        ),
        lifecycle_status=goal.lifecycle_status,
        fencing_version=goal.fencing_version,
        deletion_request_id=goal.deletion_request_id,
        created_at=goal.created_at,
        updated_at=goal.updated_at,
    )


class GoalStore:
    """Process-local goals + idempotency map until Learner Store lands."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._goals: dict[str, GoalEntity] = {}
        # (owner_user_id, key) → record
        self._idempotency: dict[tuple[str, str], IdempotencyRecord] = {}
        self._deletions: dict[str, DeletionRequest] = {}
        self._deletion_by_key: dict[tuple[str, str], str] = {}

    def put(self, goal: GoalEntity) -> GoalEntity:
        with self._lock:
            existing = self._goals.get(goal.id)
            if existing is not None and existing.lifecycle_status != "active":
                raise AppError(
                    code="DELETION_IN_PROGRESS",
                    message="Goal is unavailable while deletion is in progress",
                    status_code=409,
                )
            stored = _copy_goal(goal)
            self._goals[goal.id] = stored
            return _copy_goal(stored)

    def get(self, goal_id: str) -> GoalEntity | None:
        with self._lock:
            goal = self._goals.get(goal_id)
            if goal is None:
                return None
            return _copy_goal(goal)

    def list_for_owner(self, owner_user_id: str) -> list[GoalEntity]:
        with self._lock:
            items = [
                _copy_goal(g)
                for g in self._goals.values()
                if g.owner_user_id == owner_user_id and g.lifecycle_status == "active"
            ]
        items.sort(key=lambda g: g.created_at, reverse=True)
        return items

    def get_idempotency(
        self, owner_user_id: str, key: str, operation: str | None = None
    ) -> IdempotencyRecord | None:
        with self._lock:
            self._purge_expired_locked()
            record = self._idempotency.get((owner_user_id, key))
            if record is not None and operation is not None and record.route != operation:
                record = next(
                    (
                        item
                        for (item_owner, item_key), item in self._idempotency.items()
                        if item_owner == owner_user_id
                        and item_key == key
                        and item.route == operation
                    ),
                    None,
                )
            if record is None:
                return None
            return IdempotencyRecord(
                owner_user_id=record.owner_user_id,
                key=record.key,
                request_hash=record.request_hash,
                route=record.route,
                goal_id=record.goal_id,
                response_status=record.response_status,
                created_at=record.created_at,
            )

    def put_idempotency(self, record: IdempotencyRecord) -> IdempotencyRecord:
        with self._lock:
            self._purge_expired_locked()
            stored = IdempotencyRecord(
                owner_user_id=record.owner_user_id,
                key=record.key,
                request_hash=record.request_hash,
                route=record.route,
                goal_id=record.goal_id,
                response_status=record.response_status,
                created_at=record.created_at,
            )
            self._idempotency[(record.owner_user_id, record.key)] = stored
            return IdempotencyRecord(
                owner_user_id=stored.owner_user_id,
                key=stored.key,
                request_hash=stored.request_hash,
                route=stored.route,
                goal_id=stored.goal_id,
                response_status=stored.response_status,
                created_at=stored.created_at,
            )

    def delete_for_user(self, owner_user_id: str) -> int:
        """Remove goals + idempotency rows for a user (T8.1 deletion)."""
        with self._lock:
            goal_ids = [
                gid
                for gid, g in self._goals.items()
                if g.owner_user_id == owner_user_id
            ]
            for gid in goal_ids:
                del self._goals[gid]
            idem_keys = [
                k for k in self._idempotency if k[0] == owner_user_id
            ]
            for k in idem_keys:
                del self._idempotency[k]
            return len(goal_ids)

    def begin_deletion(
        self, owner_user_id: str, goal_id: str, key: str
    ) -> tuple[DeletionRequest, bool]:
        with self._lock:
            existing_id = self._deletion_by_key.get((owner_user_id, key))
            if existing_id:
                existing = self._deletions[existing_id]
                return DeletionRequest(**vars(existing)), False
            goal = self._goals.get(goal_id)
            if goal is None or goal.owner_user_id != owner_user_id:
                raise KeyError(goal_id)
            if goal.lifecycle_status != "active":
                raise RuntimeError("goal deletion already in progress")
            request = DeletionRequest(
                request_id=f"del_{secrets.token_urlsafe(16)}",
                owner_user_id=owner_user_id,
                goal_id=goal_id,
                key=key,
            )
            self._deletions[request.request_id] = request
            self._deletion_by_key[(owner_user_id, key)] = request.request_id
            goal.lifecycle_status = "deleting"
            goal.fencing_version += 1
            goal.deletion_request_id = request.request_id
            return DeletionRequest(**vars(request)), True

    def finish_deletion(
        self, request_id: str, *, status: str, error_code: str | None = None
    ) -> DeletionRequest:
        with self._lock:
            request = self._deletions[request_id]
            request.status = status
            request.error_code = error_code
            goal = self._goals.get(request.goal_id)
            if goal is not None and status == "delete_failed":
                goal.lifecycle_status = "delete_failed"
            return DeletionRequest(**vars(request))

    def get_deletion(self, request_id: str, owner_user_id: str) -> DeletionRequest | None:
        with self._lock:
            request = self._deletions.get(request_id)
            if request is None or request.owner_user_id != owner_user_id:
                return None
            return DeletionRequest(**vars(request))

    def get_deletion_by_key(self, owner_user_id: str, key: str) -> DeletionRequest | None:
        with self._lock:
            request_id = self._deletion_by_key.get((owner_user_id, key))
            if request_id is None:
                return None
            return DeletionRequest(**vars(self._deletions[request_id]))

    def delete_goal(self, goal_id: str, owner_user_id: str) -> bool:
        with self._lock:
            goal = self._goals.get(goal_id)
            if goal is None or goal.owner_user_id != owner_user_id:
                return False
            if goal.lifecycle_status != "deleting":
                return False
            del self._goals[goal_id]
            return True

    def clear(self) -> None:
        with self._lock:
            self._goals.clear()
            self._idempotency.clear()
            self._deletions.clear()
            self._deletion_by_key.clear()

    def _purge_expired_locked(self) -> None:
        now = time.time()
        expired = [
            k
            for k, rec in self._idempotency.items()
            if now - rec.created_at > IDEMPOTENCY_TTL_SECONDS
        ]
        for k in expired:
            del self._idempotency[k]


_goal_store: GoalStore = GoalStore()
_goal_store_backend: str = "memory"


def get_goal_store_backend() -> str:
    return _goal_store_backend


def init_goal_store(*, database_url: str | None) -> GoalStore:
    global _goal_store, _goal_store_backend
    from app.adapters.db.engine import get_session_factory
    from app.adapters.db.pg_stores import SqlAlchemyGoalStore

    if database_url and get_session_factory() is not None:
        _goal_store = SqlAlchemyGoalStore()  # type: ignore[assignment]
        _goal_store_backend = "postgres"
        return _goal_store
    if _goal_store_backend != "memory":
        _goal_store = GoalStore()
    _goal_store_backend = "memory"
    return _goal_store


def get_goal_store() -> GoalStore:
    return _goal_store


def reset_goal_store_for_tests() -> GoalStore:
    global _goal_store, _goal_store_backend
    if _goal_store_backend != "memory":
        _goal_store = GoalStore()
        _goal_store_backend = "memory"
    _goal_store.clear()
    return _goal_store


def goal_to_response_dict(goal: GoalEntity) -> dict[str, Any]:
    """Serialize domain entity to API response dict."""
    created: datetime | None = goal.created_at
    updated: datetime | None = goal.updated_at
    return {
        "id": goal.id,
        "owner_user_id": goal.owner_user_id,
        "raw_text": goal.raw_text,
        "status": goal.status.value
        if isinstance(goal.status, GoalStatus)
        else str(goal.status),
        "course_version_id": goal.course_version_id,
        "parsed_fields": dict(goal.parsed_fields),
        "plan_json": dict(goal.plan_json) if goal.plan_json is not None else None,
        "created_at": created,
        "updated_at": updated,
    }
