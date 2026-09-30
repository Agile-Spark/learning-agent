"""目标级画像存储。

目标画像在目标创建时冻结用户画像版本；之后只由该目标的诊断和学习材料更新，
用户画像后续变化不会回写既有目标。
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any

from app.core.errors import AppError
from app.domain.goal.status import GoalPhase


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class GoalProfileRecord:
    user_id: str
    goal_id: str
    profile_version: int = 1
    source_user_profile_version: int = 0
    source_material_cursor: str | None = None
    status: str = "active"
    payload: dict[str, Any] = field(default_factory=dict)
    updated_at: datetime = field(default_factory=_now)


class GoalProfileStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rows: dict[tuple[str, str], GoalProfileRecord] = {}
        self._material_cursors: set[tuple[str, str, str]] = set()

    def initialize(
        self, *, user_id: str, goal_id: str, profile_version: int, payload: dict[str, Any]
    ) -> GoalProfileRecord:
        self._assert_goal_active(user_id, goal_id)
        with self._lock:
            key = (user_id, goal_id)
            existing = self._rows.get(key)
            if existing is not None:
                return replace(existing, payload=dict(existing.payload))
            row = GoalProfileRecord(
                user_id=user_id,
                goal_id=goal_id,
                source_user_profile_version=profile_version,
                payload=dict(payload),
            )
            self._rows[key] = row
            return replace(row, payload=dict(row.payload))

    def get(self, user_id: str, goal_id: str) -> GoalProfileRecord | None:
        with self._lock:
            row = self._rows.get((user_id, goal_id))
            return replace(row, payload=dict(row.payload)) if row else None

    def update_from_material(
        self,
        *,
        user_id: str,
        goal_id: str,
        material_cursor: str,
        material: dict[str, Any],
    ) -> GoalProfileRecord:
        self._assert_goal_active(user_id, goal_id)
        with self._lock:
            current = self._rows.get((user_id, goal_id))
            if current is None:
                raise KeyError(goal_id)
            material_key = (user_id, goal_id, material_cursor)
            if material_key in self._material_cursors:
                return replace(current, payload=dict(current.payload))
            payload = dict(current.payload)
            payload["materials"] = [*payload.get("materials", []), dict(material)]
            row = replace(
                current,
                profile_version=current.profile_version + 1,
                source_material_cursor=material_cursor,
                payload=payload,
                updated_at=_now(),
            )
            self._rows[(user_id, goal_id)] = row
            self._material_cursors.add(material_key)
            return replace(row, payload=dict(row.payload))

    @staticmethod
    def _assert_goal_active(user_id: str, goal_id: str) -> None:
        from app.core.goals import get_goal_store

        goal = get_goal_store().get(goal_id)
        if goal is None or goal.owner_user_id != user_id:
            raise KeyError(goal_id)
        if goal.lifecycle_status in {"deleting", "delete_failed"}:
            raise AppError(
                code="DELETION_IN_PROGRESS",
                message="Goal is unavailable while deletion is in progress",
                status_code=409,
            )
        if goal.lifecycle_status != "active" or goal.goal_phase not in {
            GoalPhase.pending_confirmation,
            GoalPhase.confirmed,
            GoalPhase.studying,
        }:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="Goal profile is read-only",
                status_code=422,
            )

    def delete_for_goal(self, goal_id: str) -> int:
        with self._lock:
            keys = [key for key in self._rows if key[1] == goal_id]
            for key in keys:
                del self._rows[key]
            self._material_cursors = {
                cursor for cursor in self._material_cursors if cursor[1] != goal_id
            }
            return len(keys)

    def clear(self) -> None:
        with self._lock:
            self._rows.clear()
            self._material_cursors.clear()


_store: GoalProfileStore = GoalProfileStore()
_backend = "memory"


def get_goal_profile_store() -> GoalProfileStore:
    return _store


def init_goal_profile_store(*, database_url: str | None) -> GoalProfileStore:
    global _store, _backend
    from app.adapters.db.engine import get_session_factory
    from app.adapters.db.pg_stores import SqlAlchemyGoalProfileStore

    if database_url and get_session_factory() is not None:
        _store = SqlAlchemyGoalProfileStore()  # type: ignore[assignment]
        _backend = "postgres"
    else:
        if _backend != "memory":
            _store = GoalProfileStore()
        _backend = "memory"
    return _store


def reset_goal_profile_store_for_tests() -> GoalProfileStore:
    global _store, _backend
    if _backend != "memory":
        _store = GoalProfileStore()
        _backend = "memory"
    _store.clear()
    return _store
