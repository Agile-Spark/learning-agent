"""Postgres-backed profile / goal / classroom stores (MVP-5.1 T-BE-2)."""

from __future__ import annotations

import hashlib
import json
import queue
import secrets
import threading
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.adapters.db.engine import get_session_factory
from app.adapters.db.models import (
    AgentActionRow,
    AgentApprovalRow,
    AgentAttemptRow,
    AgentRunRow,
    ClassroomCheckpoint,
    ClassroomEventJournalRow,
    ClassroomOutboxRow,
    ClassroomRunJobRow,
    ClassroomThreadRow,
    DurableRecord,
    GoalDeletionRequest,
    GoalProfileMaterialRow,
    GoalProfileRow,
    IdempotencyRecordRow,
    LearnerProfile,
    LearningEventRow,
    LearningGoal,
)
from app.core.classroom import (
    IDEMPOTENCY_TTL_SECONDS as CLASSROOM_IDEMPOTENCY_TTL,
)
from app.core.classroom import (
    SSE_SUBSCRIBER_QUEUE_SIZE,
    ClassroomIdempotencyRecord,
)
from app.core.errors import AppError
from app.core.goal_profiles import GoalProfileRecord
from app.core.goals import IDEMPOTENCY_TTL_SECONDS as GOAL_IDEMPOTENCY_TTL
from app.core.goals import DeletionRequest, IdempotencyRecord
from app.core.profiles import ProfileRecord
from app.domain.classroom.models import (
    CheckpointRecord,
    ClassroomThread,
    LearningEvent,
    assert_graph_state_safe,
    copy_checkpoint,
    copy_event,
    copy_thread,
)
from app.domain.classroom.status import ClassroomPhase
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalStatus


def _require_factory() -> Any:
    factory = get_session_factory()
    if factory is None:
        msg = "DATABASE_URL required for Postgres stores"
        raise RuntimeError(msg)
    return factory


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


_DATABASE_ONLY_GOAL_DURABLE_KINDS = frozenset(
    {"practice_session", "evidence", "mastery_evidence", "mastery_projection", "badge"}
)
_DURABLE_REFERENCE_KEYS = frozenset(
    {"goal_id", "thread_id", "run_id", "practice_id", "resource_id"}
)


def _durable_references(payload: Any, resource_ids: set[str]) -> bool:
    if isinstance(payload, list):
        return any(_durable_references(value, resource_ids) for value in payload)
    if not isinstance(payload, dict):
        return False
    for key, value in payload.items():
        if key in _DURABLE_REFERENCE_KEYS and isinstance(value, str):
            if value in resource_ids:
                return True
        if isinstance(value, dict | list) and _durable_references(value, resource_ids):
            return True
    return False


def _deletion_resources(
    session: Session, goal_id: str, owner_user_id: str
) -> tuple[list[str], list[str], list[DurableRecord]]:
    thread_ids = list(
        session.scalars(
            select(ClassroomThreadRow.id).where(ClassroomThreadRow.goal_id == goal_id)
        ).all()
    )
    run_ids = (
        list(
            session.scalars(
                select(AgentRunRow.id).where(AgentRunRow.thread_id.in_(thread_ids))
            ).all()
        )
        if thread_ids
        else []
    )
    if run_ids:
        active_run = session.scalar(
            select(AgentRunRow.id)
            .where(
                AgentRunRow.id.in_(run_ids),
                AgentRunRow.status.not_in(("succeeded", "failed", "cancelled")),
            )
            .limit(1)
        )
        active_job = session.scalar(
            select(ClassroomRunJobRow.run_id)
            .where(
                ClassroomRunJobRow.run_id.in_(run_ids),
                ClassroomRunJobRow.status != "done",
            )
            .limit(1)
        )
        pending_dispatch = session.scalar(
            select(ClassroomOutboxRow.id)
            .where(
                ClassroomOutboxRow.run_id.in_(run_ids),
                ClassroomOutboxRow.event_type == "sandbox.dispatch_requested",
                ClassroomOutboxRow.delivered_at.is_(None),
            )
            .limit(1)
        )
        if active_run or active_job or pending_dispatch:
            raise AppError(
                code="DELETE_NOT_READY",
                message="Goal still has active work",
                status_code=409,
            )
        if session.scalar(
            select(AgentActionRow.id).where(AgentActionRow.run_id.in_(run_ids)).limit(1)
        ):
            raise AppError(
                code="RESOURCE_PREPARE_UNAVAILABLE",
                message="Goal sandbox actions require external cleanup",
                status_code=409,
            )

    durable_rows = session.scalars(
        select(DurableRecord).where(DurableRecord.owner_user_id == owner_user_id)
    ).all()
    practice_ids = {
        str(durable.doc_id)
        for durable in durable_rows
        if durable.kind == "practice_session"
        and (durable.payload or {}).get("goal_id") == goal_id
    }
    resource_ids = {goal_id, *thread_ids, *run_ids, *practice_ids}
    linked_durable = [
        durable
        for durable in durable_rows
        if _durable_references(durable.payload or {}, resource_ids)
    ]
    unsupported = {
        durable.kind
        for durable in linked_durable
        if durable.kind not in _DATABASE_ONLY_GOAL_DURABLE_KINDS
    }
    if unsupported or any(durable.kind == "export_object" for durable in durable_rows):
        raise AppError(
            code="RESOURCE_PREPARE_UNAVAILABLE",
            message="Goal resources require a verified external cleanup adapter",
            status_code=409,
        )
    return thread_ids, run_ids, linked_durable


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------


class SqlAlchemyProfileStore:
    def get(self, user_id: str) -> ProfileRecord | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(LearnerProfile, user_id)
            return _profile_from_row(row) if row else None
        finally:
            session.close()

    def get_or_empty(self, user_id: str) -> ProfileRecord:
        existing = self.get(user_id)
        return existing if existing is not None else ProfileRecord(user_id=user_id)

    def put(self, record: ProfileRecord) -> ProfileRecord:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(LearnerProfile, record.user_id)
            if row is None:
                row = LearnerProfile(user_id=record.user_id)
                session.add(row)
            row.role = record.role
            row.custom_label = record.custom_label
            row.tech_basics = dict(record.tech_basics)
            row.preferences = dict(record.preferences)
            row.socratic_dial_base = record.socratic_dial_base
            row.profile_version = record.profile_version
            row.profile_json = dict(record.profile_json)
            row.chat_turns = [dict(t) for t in record.chat_turns]
            session.commit()
            session.refresh(row)
            return _profile_from_row(row)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def delete_for_user(self, user_id: str) -> bool:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(LearnerProfile, user_id)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def clear(self) -> None:
        factory = _require_factory()
        session: Session = factory()
        try:
            session.execute(delete(LearnerProfile))
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


def _profile_from_row(row: LearnerProfile) -> ProfileRecord:
    return ProfileRecord(
        user_id=row.user_id,
        role=row.role,
        custom_label=row.custom_label,
        tech_basics=dict(row.tech_basics or {}),
        preferences=dict(row.preferences or {}),
        socratic_dial_base=row.socratic_dial_base,
        profile_version=int(row.profile_version or 0),
        profile_json=dict(row.profile_json or {}),
        chat_turns=[dict(t) for t in (row.chat_turns or [])],
    )


class SqlAlchemyGoalProfileStore:
    """Persistent target-scoped profile store."""

    def initialize(
        self, *, user_id: str, goal_id: str, profile_version: int, payload: dict[str, Any]
    ) -> GoalProfileRecord:
        factory = _require_factory()
        session: Session = factory()
        try:
            goal = session.scalar(
                select(LearningGoal)
                .where(LearningGoal.id == goal_id, LearningGoal.owner_user_id == user_id)
                .with_for_update()
            )
            if goal is None or goal.lifecycle_status != "active":
                raise KeyError(goal_id)
            row = session.get(GoalProfileRow, (user_id, goal_id))
            if row is None:
                row = GoalProfileRow(
                    user_id=user_id,
                    goal_id=goal_id,
                    profile_version=1,
                    source_user_profile_version=profile_version,
                    payload=dict(payload),
                )
                session.add(row)
            session.commit()
            return _goal_profile_from_row(row)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get(self, user_id: str, goal_id: str) -> GoalProfileRecord | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(GoalProfileRow, (user_id, goal_id))
            return _goal_profile_from_row(row) if row else None
        finally:
            session.close()

    def update_from_material(
        self,
        *,
        user_id: str,
        goal_id: str,
        material_cursor: str,
        material: dict[str, Any],
    ) -> GoalProfileRecord:
        factory = _require_factory()
        session: Session = factory()
        try:
            goal = session.scalar(
                select(LearningGoal)
                .where(LearningGoal.id == goal_id, LearningGoal.owner_user_id == user_id)
                .with_for_update()
            )
            if goal is None or goal.lifecycle_status != "active":
                raise KeyError(goal_id)
            row = session.scalar(
                select(GoalProfileRow)
                .where(GoalProfileRow.user_id == user_id, GoalProfileRow.goal_id == goal_id)
                .with_for_update()
            )
            if row is None:
                raise KeyError(goal_id)
            material_key = (goal_id, material_cursor, 1)
            if session.get(GoalProfileMaterialRow, material_key) is not None:
                return _goal_profile_from_row(row)
            summary = json.dumps(material, sort_keys=True, separators=(",", ":"), default=str)
            session.add(
                GoalProfileMaterialRow(
                    goal_id=goal_id,
                    material_id=material_cursor,
                    material_version=1,
                    source_type=str(material.get("type") or "unknown"),
                    source_ref=material_cursor,
                    summary_hash=hashlib.sha256(summary.encode("utf-8")).hexdigest(),
                    visibility="goal",
                )
            )
            payload = dict(row.payload or {})
            payload["materials"] = [*payload.get("materials", []), dict(material)]
            row.payload = payload
            row.profile_version = int(row.profile_version or 0) + 1
            row.source_material_cursor = material_cursor
            session.commit()
            return _goal_profile_from_row(row)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def delete_for_goal(self, goal_id: str) -> int:
        factory = _require_factory()
        session: Session = factory()
        try:
            session.execute(
                delete(GoalProfileMaterialRow).where(
                    GoalProfileMaterialRow.goal_id == goal_id
                )
            )
            result = session.execute(
                delete(GoalProfileRow).where(GoalProfileRow.goal_id == goal_id)
            )
            session.commit()
            return int(getattr(result, "rowcount", 0) or 0)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


def _goal_profile_from_row(row: GoalProfileRow) -> GoalProfileRecord:
    return GoalProfileRecord(
        user_id=row.user_id,
        goal_id=row.goal_id,
        profile_version=int(row.profile_version or 0),
        source_user_profile_version=int(row.source_user_profile_version or 0),
        source_material_cursor=row.source_material_cursor,
        status=row.status,
        payload=dict(row.payload or {}),
        updated_at=_as_utc(row.updated_at),
    )


# ---------------------------------------------------------------------------
# Goals (+ goal-scoped idempotency via shared table)
# ---------------------------------------------------------------------------


class SqlAlchemyGoalStore:
    def __init__(self) -> None:
        self._deletions: dict[str, DeletionRequest] = {}
        self._deletion_by_key: dict[tuple[str, str], str] = {}
        self._deletion_lock = threading.Lock()

    def put(self, goal: GoalEntity) -> GoalEntity:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.scalar(
                select(LearningGoal)
                .where(LearningGoal.id == goal.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if row is None:
                row = LearningGoal(id=goal.id)
                session.add(row)
            elif row.lifecycle_status != "active":
                raise AppError(
                    code="DELETION_IN_PROGRESS",
                    message="Goal is unavailable while deletion is in progress",
                    status_code=409,
                )
            row.owner_user_id = goal.owner_user_id
            row.raw_text = goal.raw_text
            row.status = (
                goal.status.value
                if isinstance(goal.status, GoalStatus)
                else str(goal.status)
            )
            row.course_version_id = goal.course_version_id
            row.parsed_fields = dict(goal.parsed_fields)
            row.plan_json = dict(goal.plan_json) if goal.plan_json is not None else None
            row.diagnostic_json = (
                dict(goal.diagnostic_json) if goal.diagnostic_json is not None else None
            )
            if row.lifecycle_status is None:
                row.lifecycle_status = "active"
            row.created_at = goal.created_at
            row.updated_at = goal.updated_at
            session.commit()
            session.refresh(row)
            return _goal_from_row(row)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def put_with_idempotency(
        self, goal: GoalEntity, record: IdempotencyRecord
    ) -> tuple[GoalEntity, bool]:
        """Atomically persist a newly-created goal and its replay record.

        The idempotency row is the serialization point.  A competing request
        waits on the primary-key lock and then reuses the committed resource.
        """
        factory = _require_factory()
        session: Session = factory()
        try:
            _purge_idempotency(session, GOAL_IDEMPOTENCY_TTL)
            existing = session.scalar(
                select(IdempotencyRecordRow)
                .where(
                    IdempotencyRecordRow.owner_user_id == record.owner_user_id,
                    IdempotencyRecordRow.operation == "goals.create",
                    IdempotencyRecordRow.normalized_client_key == record.key.strip(),
                )
                .with_for_update()
            )
            if existing is not None:
                existing_goal = session.get(LearningGoal, existing.resource_id)
                if existing_goal is None:
                    raise AppError(
                        code="NOT_FOUND", message="Resource not found", status_code=404
                    )
                session.commit()
                return _goal_from_row(existing_goal), False

            goal_row = LearningGoal(
                id=goal.id,
                owner_user_id=goal.owner_user_id,
                raw_text=goal.raw_text,
                status=goal.status.value
                if isinstance(goal.status, GoalStatus)
                else str(goal.status),
                course_version_id=goal.course_version_id,
                parsed_fields=dict(goal.parsed_fields),
                plan_json=dict(goal.plan_json) if goal.plan_json is not None else None,
                diagnostic_json=(
                    dict(goal.diagnostic_json)
                    if goal.diagnostic_json is not None
                    else None
                ),
                lifecycle_status="active",
                fencing_version=goal.fencing_version,
                deletion_request_id=goal.deletion_request_id,
                created_at=goal.created_at,
                updated_at=goal.updated_at,
            )
            session.add(goal_row)
            session.add(
                IdempotencyRecordRow(
                    owner_user_id=record.owner_user_id,
                    key=record.key,
                    operation=record.route,
                    normalized_client_key=record.key.strip(),
                    request_hash=record.request_hash,
                    route=record.route,
                    resource_id=record.goal_id,
                    response_status=record.response_status,
                    response_body=None,
                    created_at=datetime.fromtimestamp(record.created_at, tz=UTC),
                )
            )
            session.commit()
            session.refresh(goal_row)
            return _goal_from_row(goal_row), True
        except IntegrityError:
            session.rollback()
            winner = self.get_idempotency(record.owner_user_id, record.key, record.route)
            if winner is None:
                raise
            winner_goal = self.get(winner.goal_id)
            if winner_goal is None:
                raise AppError(
                    code="NOT_FOUND", message="Resource not found", status_code=404
                ) from None
            return winner_goal, False
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get(self, goal_id: str) -> GoalEntity | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(LearningGoal, goal_id)
            return _goal_from_row(row) if row else None
        finally:
            session.close()

    def list_for_owner(self, owner_user_id: str) -> list[GoalEntity]:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(LearningGoal)
                .where(
                    LearningGoal.owner_user_id == owner_user_id,
                    LearningGoal.lifecycle_status == "active",
                )
                .order_by(LearningGoal.created_at.desc())
            ).all()
            return [_goal_from_row(r) for r in rows]
        finally:
            session.close()

    def get_idempotency(
        self, owner_user_id: str, key: str, operation: str | None = "goals.create"
    ) -> IdempotencyRecord | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            _purge_idempotency(session, GOAL_IDEMPOTENCY_TTL)
            query = select(IdempotencyRecordRow).where(
                IdempotencyRecordRow.owner_user_id == owner_user_id,
                IdempotencyRecordRow.normalized_client_key == key.strip(),
            )
            if operation is not None:
                query = query.where(IdempotencyRecordRow.operation == operation)
            row = session.scalar(query)
            if row is None:
                return None
            return IdempotencyRecord(
                owner_user_id=row.owner_user_id,
                key=row.key,
                request_hash=row.request_hash,
                route=row.route,
                goal_id=row.resource_id or "",
                response_status=row.response_status,
                created_at=_as_utc(row.created_at).timestamp(),
            )
        finally:
            session.close()

    def put_idempotency(self, record: IdempotencyRecord) -> IdempotencyRecord:
        factory = _require_factory()
        session: Session = factory()
        try:
            _purge_idempotency(session, GOAL_IDEMPOTENCY_TTL)
            row = session.scalar(
                select(IdempotencyRecordRow).where(
                    IdempotencyRecordRow.owner_user_id == record.owner_user_id,
                    IdempotencyRecordRow.operation == record.route,
                    IdempotencyRecordRow.normalized_client_key == record.key.strip(),
                )
            )
            if row is None:
                row = IdempotencyRecordRow(
                    owner_user_id=record.owner_user_id,
                    key=record.key,
                    operation=record.route,
                    normalized_client_key=record.key.strip(),
                )
                session.add(row)
            row.request_hash = record.request_hash
            row.route = record.route
            row.resource_id = record.goal_id
            row.response_status = record.response_status
            row.response_body = None
            row.operation = row.operation or record.route
            row.normalized_client_key = record.key.strip()
            row.created_at = datetime.fromtimestamp(record.created_at, tz=UTC)
            session.commit()
            return IdempotencyRecord(
                owner_user_id=record.owner_user_id,
                key=record.key,
                request_hash=record.request_hash,
                route=record.route,
                goal_id=record.goal_id,
                response_status=record.response_status,
                created_at=record.created_at,
            )
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def delete_for_user(self, owner_user_id: str) -> int:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(LearningGoal).where(LearningGoal.owner_user_id == owner_user_id)
            ).all()
            count = len(rows)
            goal_ids = [row.id for row in rows]
            for row in rows:
                session.delete(row)
            if goal_ids:
                session.execute(
                    delete(IdempotencyRecordRow).where(
                        IdempotencyRecordRow.owner_user_id == owner_user_id,
                        IdempotencyRecordRow.resource_id.in_(goal_ids),
                        ~IdempotencyRecordRow.route.like("%classroom%"),
                    )
                )
            session.commit()
            return count
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def begin_deletion(
        self, owner_user_id: str, goal_id: str, key: str
    ) -> tuple[DeletionRequest, bool]:
        factory = _require_factory()
        session: Session = factory()
        try:
            existing = session.scalar(select(GoalDeletionRequest).where(
                GoalDeletionRequest.owner_user_id == owner_user_id,
                GoalDeletionRequest.idempotency_key == key,
            ))
            if existing is not None:
                return _deletion_from_row(existing), False
            goal = session.scalar(
                select(LearningGoal)
                .where(
                    LearningGoal.id == goal_id,
                    LearningGoal.owner_user_id == owner_user_id,
                )
                .with_for_update()
            )
            if goal is None:
                raise KeyError(goal_id)
            if goal.lifecycle_status != "active":
                raise RuntimeError("goal deletion already in progress")
            _deletion_resources(session, goal_id, owner_user_id)
            row = GoalDeletionRequest(
                request_id=f"del_{secrets.token_urlsafe(16)}",
                owner_user_id=owner_user_id,
                goal_id=goal_id,
                idempotency_key=key,
                status="processing",
            )
            session.add(row)
            goal.lifecycle_status = "deleting"
            goal.fencing_version = int(goal.fencing_version or 0) + 1
            goal.deletion_request_id = row.request_id
            session.commit()
            return _deletion_from_row(row), True
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def finish_deletion(
        self, request_id: str, *, status: str, error_code: str | None = None
    ) -> DeletionRequest:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(GoalDeletionRequest, request_id)
            if row is None:
                raise KeyError(request_id)
            row.status = status
            row.error_code = error_code
            if status == "delete_failed":
                goal = session.get(LearningGoal, row.goal_id)
                if goal is not None and goal.deletion_request_id == request_id:
                    goal.lifecycle_status = "delete_failed"
            session.commit()
            return _deletion_from_row(row)
        finally:
            session.close()

    def get_deletion(self, request_id: str, owner_user_id: str) -> DeletionRequest | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.scalar(select(GoalDeletionRequest).where(
                GoalDeletionRequest.request_id == request_id,
                GoalDeletionRequest.owner_user_id == owner_user_id,
            ))
            return _deletion_from_row(row) if row else None
        finally:
            session.close()

    def get_deletion_by_key(self, owner_user_id: str, key: str) -> DeletionRequest | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.scalar(select(GoalDeletionRequest).where(
                GoalDeletionRequest.owner_user_id == owner_user_id,
                GoalDeletionRequest.idempotency_key == key,
            ))
            return _deletion_from_row(row) if row else None
        finally:
            session.close()

    def delete_goal(self, goal_id: str, owner_user_id: str) -> bool:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.scalar(
                select(LearningGoal).where(
                    LearningGoal.id == goal_id,
                    LearningGoal.owner_user_id == owner_user_id,
                ).with_for_update()
            )
            if row is None:
                return False

            if row.lifecycle_status != "deleting":
                return False

            request = (
                session.get(GoalDeletionRequest, row.deletion_request_id)
                if row.deletion_request_id
                else None
            )
            if request is None or request.status != "processing":
                raise AppError(
                    code="DELETE_FAILED",
                    message="Goal deletion request is not active",
                    status_code=409,
                )

            thread_ids, run_ids, linked_durable = _deletion_resources(
                session, goal_id, owner_user_id
            )
            resource_ids = {goal_id, *thread_ids, *run_ids}
            resource_ids.update(
                str(durable.doc_id)
                for durable in linked_durable
                if durable.kind == "practice_session"
            )

            if run_ids:
                session.execute(
                    delete(AgentApprovalRow).where(AgentApprovalRow.run_id.in_(run_ids))
                )
                session.execute(
                    delete(AgentActionRow).where(AgentActionRow.run_id.in_(run_ids))
                )
                session.execute(
                    delete(ClassroomOutboxRow).where(
                        ClassroomOutboxRow.run_id.in_(run_ids)
                    )
                )
                session.execute(
                    delete(ClassroomRunJobRow).where(
                        ClassroomRunJobRow.run_id.in_(run_ids)
                    )
                )
                session.execute(
                    delete(AgentAttemptRow).where(AgentAttemptRow.run_id.in_(run_ids))
                )
                session.execute(delete(AgentRunRow).where(AgentRunRow.id.in_(run_ids)))

            if thread_ids:
                session.execute(
                    delete(ClassroomEventJournalRow).where(
                        ClassroomEventJournalRow.thread_id.in_(thread_ids)
                    )
                )
                session.execute(
                    delete(LearningEventRow).where(
                        LearningEventRow.thread_id.in_(thread_ids)
                    )
                )
                session.execute(
                    delete(ClassroomCheckpoint).where(
                        ClassroomCheckpoint.thread_id.in_(thread_ids)
                    )
                )
                session.execute(
                    delete(ClassroomThreadRow).where(
                        ClassroomThreadRow.id.in_(thread_ids)
                    )
                )
            session.execute(delete(GoalProfileRow).where(GoalProfileRow.goal_id == goal_id))
            session.execute(
                delete(GoalProfileMaterialRow).where(
                    GoalProfileMaterialRow.goal_id == goal_id
                )
            )

            for durable in linked_durable:
                session.delete(durable)

            session.execute(
                delete(IdempotencyRecordRow).where(
                    IdempotencyRecordRow.owner_user_id == owner_user_id,
                    IdempotencyRecordRow.resource_id.in_(resource_ids),
                )
            )
            session.delete(row)
            request.status = "purge_pending"
            session.commit()
            return True
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def clear(self) -> None:
        factory = _require_factory()
        session: Session = factory()
        try:
            session.execute(delete(LearningGoal))
            session.execute(delete(GoalDeletionRequest))
            session.execute(
                delete(IdempotencyRecordRow).where(
                    IdempotencyRecordRow.route.like("%/goals%")
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


def _deletion_from_row(row: GoalDeletionRequest) -> DeletionRequest:
    return DeletionRequest(
        request_id=row.request_id,
        owner_user_id=row.owner_user_id,
        goal_id=row.goal_id,
        key=row.idempotency_key,
        status=row.status,
        error_code=row.error_code,
        created_at=_as_utc(row.created_at).timestamp(),
    )


def _goal_from_row(row: LearningGoal) -> GoalEntity:
    return GoalEntity(
        id=row.id,
        owner_user_id=row.owner_user_id,
        raw_text=row.raw_text,
        status=GoalStatus(row.status),
        course_version_id=row.course_version_id,
        parsed_fields=dict(row.parsed_fields or {}),
        plan_json=dict(row.plan_json) if row.plan_json is not None else None,
        diagnostic_json=(
            dict(row.diagnostic_json) if row.diagnostic_json is not None else None
        ),
        lifecycle_status=row.lifecycle_status,
        fencing_version=int(row.fencing_version or 0),
        deletion_request_id=row.deletion_request_id,
        created_at=_as_utc(row.created_at),
        updated_at=_as_utc(row.updated_at),
    )


def _purge_idempotency(session: Session, ttl_seconds: int) -> None:
    cutoff = datetime.now(UTC).timestamp() - ttl_seconds
    cutoff_dt = datetime.fromtimestamp(cutoff, tz=UTC)
    session.execute(
        delete(IdempotencyRecordRow).where(
            IdempotencyRecordRow.created_at < cutoff_dt
        )
    )


# ---------------------------------------------------------------------------
# Classroom thread / events / idempotency (SSE + turn lease stay process-local)
# ---------------------------------------------------------------------------


class SqlAlchemyThreadStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._in_flight: set[str] = set()
        self._subscribers: dict[str, list[queue.Queue[LearningEvent]]] = {}

    def put(self, thread: ClassroomThread) -> ClassroomThread:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(ClassroomThreadRow, thread.id)
            if row is None:
                row = ClassroomThreadRow(id=thread.id)
                session.add(row)
            _apply_thread_row(row, thread)
            session.commit()
            return self.get(thread.id) or copy_thread(thread)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get(self, thread_id: str) -> ClassroomThread | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(ClassroomThreadRow, thread_id)
            if row is None:
                return None
            event_ids = _event_ids_for_thread(session, thread_id)
            return _thread_from_row(row, event_ids)
        finally:
            session.close()

    def get_by_goal(self, goal_id: str) -> ClassroomThread | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.scalar(
                select(ClassroomThreadRow).where(ClassroomThreadRow.goal_id == goal_id)
            )
            if row is None:
                return None
            event_ids = _event_ids_for_thread(session, row.id)
            return _thread_from_row(row, event_ids)
        finally:
            session.close()

    def list_for_owner(self, owner_user_id: str) -> list[ClassroomThread]:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(ClassroomThreadRow).where(
                    ClassroomThreadRow.owner_user_id == owner_user_id
                )
            ).all()
            return [
                _thread_from_row(r, _event_ids_for_thread(session, r.id)) for r in rows
            ]
        finally:
            session.close()

    def delete_for_user(self, owner_user_id: str) -> int:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(ClassroomThreadRow).where(
                    ClassroomThreadRow.owner_user_id == owner_user_id
                )
            ).all()
            thread_ids = [r.id for r in rows]
            for tid in thread_ids:
                session.execute(
                    delete(LearningEventRow).where(LearningEventRow.thread_id == tid)
                )
                session.execute(
                    delete(ClassroomCheckpoint).where(
                        ClassroomCheckpoint.thread_id == tid
                    )
                )
                with self._lock:
                    self._in_flight.discard(tid)
                    self._subscribers.pop(tid, None)
            for row in rows:
                session.delete(row)
            session.execute(
                delete(IdempotencyRecordRow).where(
                    IdempotencyRecordRow.owner_user_id == owner_user_id,
                    IdempotencyRecordRow.route.like("%classroom%"),
                )
            )
            session.commit()
            return len(thread_ids)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def delete_for_goal(self, goal_id: str) -> int:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(ClassroomThreadRow).where(ClassroomThreadRow.goal_id == goal_id)
            ).all()
            for row in rows:
                session.execute(
                    delete(LearningEventRow).where(LearningEventRow.thread_id == row.id)
                )
                session.execute(
                    delete(ClassroomCheckpoint).where(ClassroomCheckpoint.thread_id == row.id)
                )
                with self._lock:
                    self._in_flight.discard(row.id)
                    self._subscribers.pop(row.id, None)
                session.delete(row)
            session.commit()
            return len(rows)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def append_event(self, event: LearningEvent) -> LearningEvent:
        factory = _require_factory()
        session: Session = factory()
        try:
            max_seq = session.scalar(
                select(func.coalesce(func.max(LearningEventRow.seq), 0)).where(
                    LearningEventRow.thread_id == event.thread_id
                )
            )
            seq = int(max_seq or 0) + 1
            row = LearningEventRow(
                id=event.id,
                thread_id=event.thread_id,
                seq=seq,
                event_type=event.event_type,
                payload=dict(event.payload),
                created_at=event.created_at,
            )
            session.add(row)
            thread_row = session.get(ClassroomThreadRow, event.thread_id)
            if thread_row is not None:
                thread_row.updated_at = event.created_at
            session.commit()
            stored = LearningEvent(
                id=event.id,
                thread_id=event.thread_id,
                event_type=event.event_type,
                payload=dict(event.payload),
                created_at=_as_utc(event.created_at),
            )
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

        with self._lock:
            waiters = list(self._subscribers.get(event.thread_id, []))
        for waiter in waiters:
            try:
                waiter.put_nowait(copy_event(stored))
            except queue.Full:
                pass
        return copy_event(stored)

    def get_event(self, event_id: str) -> LearningEvent | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(LearningEventRow, event_id)
            return _event_from_row(row) if row else None
        finally:
            session.close()

    def list_events(self, thread_id: str, *, limit: int = 20) -> list[LearningEvent]:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(LearningEventRow)
                .where(LearningEventRow.thread_id == thread_id)
                .order_by(LearningEventRow.seq.desc())
                .limit(limit)
            ).all()
            rows = list(reversed(rows))
            return [_event_from_row(r) for r in rows]
        finally:
            session.close()

    def list_events_page(
        self,
        thread_id: str,
        *,
        limit: int = 200,
        before_seq: int | None = None,
    ) -> tuple[list[LearningEvent], bool]:
        factory = _require_factory()
        session: Session = factory()
        try:
            stmt = select(LearningEventRow).where(
                LearningEventRow.thread_id == thread_id
            )
            if before_seq is not None:
                stmt = stmt.where(LearningEventRow.seq < before_seq)
            stmt = stmt.order_by(LearningEventRow.seq.desc()).limit(limit + 1)
            rows = list(session.scalars(stmt).all())
            has_more = len(rows) > limit
            rows = list(reversed(rows[:limit]))
            return [_event_from_row(r) for r in rows], has_more
        finally:
            session.close()

    def list_events_after(
        self, thread_id: str, after_event_id: str | None
    ) -> list[LearningEvent]:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(LearningEventRow)
                .where(LearningEventRow.thread_id == thread_id)
                .order_by(LearningEventRow.seq.asc())
            ).all()
            if after_event_id is None:
                return [_event_from_row(r) for r in rows]
            start = 0
            for i, row in enumerate(rows):
                if row.id == after_event_id:
                    start = i + 1
                    break
            else:
                start = 0
            return [_event_from_row(r) for r in rows[start:]]
        finally:
            session.close()

    def event_ids(self, thread_id: str) -> list[str]:
        factory = _require_factory()
        session: Session = factory()
        try:
            return _event_ids_for_thread(session, thread_id)
        finally:
            session.close()

    def subscribe(self, thread_id: str) -> queue.Queue[LearningEvent]:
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
        factory = _require_factory()
        session: Session = factory()
        try:
            _purge_idempotency(session, CLASSROOM_IDEMPOTENCY_TTL)
            row = session.scalar(
                select(IdempotencyRecordRow).where(
                    IdempotencyRecordRow.owner_user_id == owner_user_id,
                    IdempotencyRecordRow.operation == "classroom",
                    IdempotencyRecordRow.normalized_client_key == key.strip(),
                )
            )
            if row is None:
                return None
            return ClassroomIdempotencyRecord(
                owner_user_id=row.owner_user_id,
                key=row.key,
                request_hash=row.request_hash,
                route=row.route,
                resource_id=row.resource_id or "",
                response_status=row.response_status,
                response_body=dict(row.response_body or {}),
                created_at=_as_utc(row.created_at).timestamp(),
            )
        finally:
            session.close()

    def put_idempotency(
        self, record: ClassroomIdempotencyRecord
    ) -> ClassroomIdempotencyRecord:
        factory = _require_factory()
        session: Session = factory()
        try:
            _purge_idempotency(session, CLASSROOM_IDEMPOTENCY_TTL)
            row = session.scalar(
                select(IdempotencyRecordRow).where(
                    IdempotencyRecordRow.owner_user_id == record.owner_user_id,
                    IdempotencyRecordRow.operation == "classroom",
                    IdempotencyRecordRow.normalized_client_key == record.key.strip(),
                )
            )
            if row is None:
                row = IdempotencyRecordRow(
                    owner_user_id=record.owner_user_id,
                    key=record.key,
                    operation="classroom",
                    normalized_client_key=record.key.strip(),
                )
                session.add(row)
            row.request_hash = record.request_hash
            row.route = record.route
            row.resource_id = record.resource_id
            row.response_status = record.response_status
            row.response_body = dict(record.response_body)
            row.created_at = datetime.fromtimestamp(record.created_at, tz=UTC)
            session.commit()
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
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def clear(self) -> None:
        factory = _require_factory()
        session: Session = factory()
        try:
            session.execute(delete(LearningEventRow))
            session.execute(delete(ClassroomThreadRow))
            session.execute(
                delete(IdempotencyRecordRow).where(
                    IdempotencyRecordRow.route.like("%classroom%")
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
        with self._lock:
            self._in_flight.clear()
            self._subscribers.clear()


def _event_ids_for_thread(session: Session, thread_id: str) -> list[str]:
    rows = session.scalars(
        select(LearningEventRow.id)
        .where(LearningEventRow.thread_id == thread_id)
        .order_by(LearningEventRow.seq.asc())
    ).all()
    return [str(r) for r in rows]


def _apply_thread_row(row: ClassroomThreadRow, thread: ClassroomThread) -> None:
    row.goal_id = thread.goal_id
    row.owner_user_id = thread.owner_user_id
    row.course_version_id = thread.course_version_id
    row.phase = (
        thread.phase.value
        if isinstance(thread.phase, ClassroomPhase)
        else str(thread.phase)
    )
    row.current_node_id = thread.current_node_id
    row.checkpoint_ref = thread.checkpoint_ref
    row.intensity = thread.intensity
    row.dial = float(thread.dial)
    row.script_level = thread.script_level
    row.same_level_attempt_count = int(thread.same_level_attempt_count)
    row.help_pending_retest = bool(thread.help_pending_retest)
    row.schema_version = int(thread.schema_version)
    row.created_at = thread.created_at
    row.updated_at = thread.updated_at


def _thread_from_row(
    row: ClassroomThreadRow, event_ids: list[str]
) -> ClassroomThread:
    return ClassroomThread(
        id=row.id,
        goal_id=row.goal_id,
        owner_user_id=row.owner_user_id,
        course_version_id=row.course_version_id,
        phase=ClassroomPhase(row.phase),
        current_node_id=row.current_node_id,
        checkpoint_ref=row.checkpoint_ref,
        intensity=row.intensity,
        dial=float(row.dial),
        script_level=row.script_level,
        same_level_attempt_count=int(row.same_level_attempt_count),
        help_pending_retest=bool(row.help_pending_retest),
        schema_version=int(row.schema_version),
        event_ids=list(event_ids),
        created_at=_as_utc(row.created_at),
        updated_at=_as_utc(row.updated_at),
    )


def _event_from_row(row: LearningEventRow) -> LearningEvent:
    return LearningEvent(
        id=row.id,
        thread_id=row.thread_id,
        event_type=row.event_type,
        payload=dict(row.payload or {}),
        created_at=_as_utc(row.created_at),
        seq=int(row.seq) if row.seq is not None else None,
    )


# ---------------------------------------------------------------------------
# Checkpoint
# ---------------------------------------------------------------------------


class SqlAlchemyCheckpointStore:
    def save(self, record: CheckpointRecord) -> CheckpointRecord:
        assert_graph_state_safe(record.graph_state)
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(ClassroomCheckpoint, record.checkpoint_id)
            if row is None:
                row = ClassroomCheckpoint(checkpoint_id=record.checkpoint_id)
                session.add(row)
            row.thread_id = record.thread_id
            row.schema_version = record.schema_version
            row.graph_state = dict(record.graph_state)
            row.parent_checkpoint_id = record.parent_checkpoint_id
            row.updated_at = record.updated_at
            session.commit()
            return copy_checkpoint(record)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get(self, checkpoint_id: str) -> CheckpointRecord | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.get(ClassroomCheckpoint, checkpoint_id)
            if row is None:
                return None
            return CheckpointRecord(
                checkpoint_id=row.checkpoint_id,
                thread_id=row.thread_id,
                schema_version=row.schema_version,
                graph_state=dict(row.graph_state or {}),
                updated_at=_as_utc(row.updated_at),
                parent_checkpoint_id=row.parent_checkpoint_id,
            )
        finally:
            session.close()

    def delete_for_thread_ids(self, thread_ids: set[str]) -> int:
        if not thread_ids:
            return 0
        factory = _require_factory()
        session: Session = factory()
        try:
            result = session.execute(
                delete(ClassroomCheckpoint).where(
                    ClassroomCheckpoint.thread_id.in_(thread_ids)
                )
            )
            session.commit()
            return int(getattr(result, "rowcount", 0) or 0)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def clear(self) -> None:
        factory = _require_factory()
        session: Session = factory()
        try:
            session.execute(delete(ClassroomCheckpoint))
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
