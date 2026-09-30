"""Durable project writes fenced by the authoritative Goal row transaction.

Uses the existing durable_record table. No memory hydration or write-through
hooks are involved: project, stages, idempotency, badges and outbox commit as
one unit, with the Goal lock held until commit.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import asdict, replace
from datetime import UTC, datetime
from typing import Any, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.db.engine import get_session_factory
from app.adapters.db.models import DurableRecord, LearningGoal
from app.core.errors import AppError
from app.core.goal_read_only import assert_goal_writes_enabled
from app.core.project import IDEMPOTENCY_TTL_SECONDS, ProjectIdempotencyRecord, ProjectStore
from app.domain.badge.models import BadgeAwardRecord
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalPhase
from app.domain.project.models import GoalProjectRecord, ProjectOutboxEvent, ProjectStageRecord

T = TypeVar("T")


def _decode[T](model: type[T], payload: dict[str, Any]) -> T:
    values = dict(payload)
    for name in ("created_at", "updated_at", "earned_at", "submitted_at", "completed_at"):
        if values.get(name) and isinstance(values[name], str):
            values[name] = datetime.fromisoformat(values[name])
    for name in ("stage_ids", "required_checklist", "artifact_refs", "last_reason_codes"):
        if name in values:
            values[name] = tuple(values[name])
    return model(**values)


class SqlAlchemyProjectStore(ProjectStore):
    durable_transactions = True

    def __init__(self) -> None:
        self._session: ContextVar[Session | None] = ContextVar("project_session", default=None)
        self._goal: ContextVar[LearningGoal | None] = ContextVar("project_goal", default=None)

    def run_transaction(self, goal: GoalEntity, fn: Callable[[], T]) -> T:
        assert_goal_writes_enabled()
        factory = get_session_factory()
        if factory is None:
            raise RuntimeError("Database engine is not initialized")
        if self._session.get() is not None:
            return fn()
        with factory.begin() as session:
            if session.bind is not None and session.bind.dialect.name == "sqlite":
                session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            row = session.scalar(
                select(LearningGoal).where(LearningGoal.id == goal.id).with_for_update()
            )
            if row is None or row.owner_user_id != goal.owner_user_id:
                raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
            if row.lifecycle_status in {"deleting", "delete_failed"}:
                code = (
                    "GOAL_DELETING" if row.lifecycle_status == "deleting" else "GOAL_DELETE_FAILED"
                )
                raise AppError(code=code, message="Goal writes are blocked", status_code=409)
            if row.lifecycle_status != "active" or row.goal_phase not in {
                GoalPhase.confirmed.value,
                GoalPhase.studying.value,
            }:
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Goal project is read-only",
                    status_code=422,
                )
            if row.migration_status != "ready":
                raise AppError(
                    code="MIGRATION_RECONCILIATION_REQUIRED",
                    message="Goal requires reconciliation",
                    status_code=409,
                )
            if (
                row.fencing_version != goal.fencing_version
                or row.goal_phase != goal.goal_phase.value
            ):
                raise AppError(
                    code="STALE_FENCING", message="Goal write lease is stale", status_code=409
                )
            token = self._session.set(session)
            goal_token = self._goal.set(row)
            try:
                return fn()
            finally:
                self._goal.reset(goal_token)
                self._session.reset(token)

    def _get(self, kind: str, doc_id: str) -> dict[str, Any] | None:
        session = self._session.get()
        if session is not None:
            row = session.get(DurableRecord, (kind, doc_id))
            return dict(row.payload) if row else None
        factory = get_session_factory()
        if factory is None:
            raise RuntimeError("Database engine is not initialized")
        with factory() as session:
            row = session.get(DurableRecord, (kind, doc_id))
            return dict(row.payload) if row else None

    def _list(self, kind: str) -> list[dict[str, Any]]:
        session = self._session.get()
        stmt = (
            select(DurableRecord).where(DurableRecord.kind == kind).order_by(DurableRecord.doc_id)
        )
        if session is not None:
            session.flush()
            return [dict(r.payload) for r in session.scalars(stmt)]
        factory = get_session_factory()
        if factory is None:
            raise RuntimeError("Database engine is not initialized")
        with factory() as session:
            return [dict(r.payload) for r in session.scalars(stmt)]

    def _put(self, kind: str, doc_id: str, owner: str, payload: dict[str, Any]) -> None:
        assert_goal_writes_enabled()
        session, goal = self._session.get(), self._goal.get()
        if session is None or goal is None:
            raise RuntimeError("Project writes require a fenced Goal transaction")
        goal_id = payload.get("goal_id") or (payload.get("payload") or {}).get("goal_id")
        if owner != goal.owner_user_id or goal_id != goal.id:
            raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
        row = session.get(DurableRecord, (kind, doc_id))
        if row is None:
            session.add(
                DurableRecord(kind=kind, doc_id=doc_id, owner_user_id=owner, payload=payload)
            )
        else:
            row.payload = payload
            row.updated_at = datetime.now(UTC)
        session.flush()

    def get_project_by_goal(self, goal_id: str) -> GoalProjectRecord | None:
        # Existing documents use their original project id as the primary key.
        for item in self._list("project"):
            if item["goal_id"] == goal_id:
                return _decode(GoalProjectRecord, item)
        return None

    def put_project(self, project: GoalProjectRecord) -> GoalProjectRecord:
        self._put("project", project.id, project.owner_user_id, project.to_dict())
        return project

    def get_stage(self, stage_id: str) -> ProjectStageRecord | None:
        item = self._get("project_stage", stage_id)
        return _decode(ProjectStageRecord, item) if item else None

    def put_stage(self, stage: ProjectStageRecord) -> ProjectStageRecord:
        self._put("project_stage", stage.id, stage.owner_user_id, stage.to_dict())
        return stage

    def list_stages_for_goal(self, goal_id: str) -> list[ProjectStageRecord]:
        return sorted(
            (
                _decode(ProjectStageRecord, p)
                for p in self._list("project_stage")
                if p["goal_id"] == goal_id
            ),
            key=lambda s: (s.order, s.id),
        )

    @staticmethod
    def _idempotency_id(owner: str, key: str) -> str:
        return hashlib.sha256(f"{owner}\0{key}".encode()).hexdigest()

    def get_idempotency(self, owner_user_id: str, key: str) -> ProjectIdempotencyRecord | None:
        item = self._get("project_idempotency", self._idempotency_id(owner_user_id, key))
        if item is None or time.time() - item["created_at"] > IDEMPOTENCY_TTL_SECONDS:
            return None
        return ProjectIdempotencyRecord(**item)

    def put_idempotency(self, record: ProjectIdempotencyRecord) -> ProjectIdempotencyRecord:
        self._put(
            "project_idempotency",
            self._idempotency_id(record.owner_user_id, record.key),
            record.owner_user_id,
            asdict(record),
        )
        return record

    def append_outbox_pending(self, event: ProjectOutboxEvent) -> ProjectOutboxEvent:
        stored = replace(event, committed=False, published=False)
        goal = self._goal.get()
        if goal is None:
            raise RuntimeError("Project writes require a fenced Goal transaction")
        owner = str(
            stored.payload.get("owner_user_id")
            or stored.payload.get("user_id")
            or goal.owner_user_id
        )
        self._put("project_outbox", stored.id, owner, stored.to_dict())
        return stored

    def _update_outbox(self, event_id: str, **updates: Any) -> ProjectOutboxEvent:
        payload = self._get("project_outbox", event_id)
        if payload is None:
            raise KeyError(event_id)
        event = _decode(ProjectOutboxEvent, payload)
        if updates.get("published") and not event.committed:
            raise RuntimeError("Cannot publish uncommitted project outbox")
        event = replace(event, **updates)
        goal = self._goal.get()
        if goal is None:
            raise RuntimeError("Project writes require a fenced Goal transaction")
        owner = str(
            event.payload.get("owner_user_id") or event.payload.get("user_id") or goal.owner_user_id
        )
        self._put("project_outbox", event.id, owner, event.to_dict())
        return event

    def commit_outbox(self, event_id: str) -> ProjectOutboxEvent:
        return self._update_outbox(event_id, committed=True)

    def publish_outbox(self, event_id: str) -> ProjectOutboxEvent:
        # Visibility only occurs when the enclosing database transaction commits.
        return self._update_outbox(event_id, published=True)

    def list_all_outbox(self) -> list[ProjectOutboxEvent]:
        return sorted(
            (_decode(ProjectOutboxEvent, p) for p in self._list("project_outbox")),
            key=lambda e: (e.created_at, e.id),
        )

    def list_published_outbox(self) -> list[ProjectOutboxEvent]:
        return [e for e in self.list_all_outbox() if e.published]

    def award_badge(self, award: BadgeAwardRecord) -> tuple[BadgeAwardRecord, bool]:
        # The user row serializes cross-goal badge uniqueness for the same user.
        from app.adapters.db.models import UserAccount

        session = self._session.get()
        assert session is not None
        session.scalar(select(UserAccount).where(UserAccount.id == award.user_id).with_for_update())
        for payload in self._list("badge"):
            if payload["user_id"] == award.user_id and payload["badge_code"] == award.badge_code:
                return _decode(BadgeAwardRecord, payload), False
        self._put("badge", award.id, award.user_id, award.to_dict())
        return award, True

    def clear(self) -> None:
        # Test reset switches back to memory; production records are retained.
        pass
