"""Postgres-backed profile / goal / classroom stores (MVP-5.1 T-BE-2)."""

from __future__ import annotations

import hashlib
import json
import queue
import secrets
import threading
from collections.abc import Sequence
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.adapters.db.engine import get_session_factory
from app.adapters.db.models import (
    AgentActionRow,
    AgentRunRow,
    ClassroomCheckpoint,
    ClassroomOutboxRow,
    ClassroomRunJobRow,
    ClassroomThreadRow,
    DurableRecord,
    GoalConversationRunRow,
    GoalConversationStateRow,
    GoalConversationTurnRow,
    GoalDeletionRequest,
    GoalProfileMaterialRow,
    GoalProfileRow,
    GoalSyllabusNodeRow,
    GoalSyllabusVersionRow,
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
from app.core.goal_read_only import assert_goal_writes_enabled
from app.core.goals import IDEMPOTENCY_TTL_SECONDS as GOAL_IDEMPOTENCY_TTL
from app.core.goals import (
    DeletionRequest,
    IdempotencyRecord,
    _check_conversation_quota,
    _check_topic_completion_eligibility,
    hash_request_body,
)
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
from app.domain.goal.conversation import with_clarification_warning
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalPhase, GoalStatus, phase_from_legacy_status
from app.domain.goal.topic import TopicCandidate, assess_topic
from app.domain.plan.syllabus_v1 import parse_syllabus, versioned_syllabus_payload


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
        if durable.kind == "practice_session" and (durable.payload or {}).get("goal_id") == goal_id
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

    @staticmethod
    def _require_writable_goal(goal: LearningGoal | None, goal_id: str) -> None:
        if goal is None:
            raise KeyError(goal_id)
        if goal.lifecycle_status in {"deleting", "delete_failed"}:
            raise AppError(
                code="DELETION_IN_PROGRESS",
                message="Goal is unavailable while deletion is in progress",
                status_code=409,
            )
        if goal.lifecycle_status != "active" or goal.goal_phase not in {
            GoalPhase.pending_confirmation.value,
            GoalPhase.confirmed.value,
            GoalPhase.studying.value,
        }:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="Goal profile is read-only",
                status_code=422,
            )
        _require_reconciled_goal(goal)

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
            self._require_writable_goal(goal, goal_id)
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
            self._require_writable_goal(goal, goal_id)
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
                delete(GoalProfileMaterialRow).where(GoalProfileMaterialRow.goal_id == goal_id)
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


def _require_reconciled_goal(goal: LearningGoal) -> None:
    if goal.migration_status != "ready":
        raise AppError(
            code="MIGRATION_RECONCILIATION_REQUIRED",
            message="Historical goal requires migration reconciliation",
            status_code=409,
        )


class SqlAlchemyGoalStore:
    def __init__(self) -> None:
        self._deletions: dict[str, DeletionRequest] = {}
        self._deletion_by_key: dict[tuple[str, str], str] = {}
        self._deletion_lock = threading.Lock()

    def archive_goal(self, goal_id: str, owner_user_id: str, idempotency_key: str) -> GoalEntity:
        assert_goal_writes_enabled()
        factory = _require_factory()
        with factory.begin() as session:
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
            _require_reconciled_goal(goal)
            operation = "goals.archive"
            replay = session.get(IdempotencyRecordRow, (owner_user_id, operation, idempotency_key))
            if replay is not None:
                if replay.resource_id != goal_id:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency-Key reused for another goal",
                        status_code=409,
                    )
                return _goal_from_row(goal)
            if goal.lifecycle_status != "active" or goal.goal_phase != GoalPhase.completed.value:
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Only a completed goal can be archived",
                    status_code=422,
                )
            goal.goal_phase = GoalPhase.archived.value
            goal.status = GoalStatus.archived.value
            goal.fencing_version = int(goal.fencing_version or 0) + 1
            goal.updated_at = datetime.now(UTC)
            session.add(
                IdempotencyRecordRow(
                    owner_user_id=owner_user_id,
                    operation=operation,
                    key=idempotency_key,
                    normalized_client_key=idempotency_key,
                    request_hash=hash_request_body({"goal_id": goal_id}),
                    route="POST /goals/{goal_id}/archive",
                    resource_id=goal_id,
                    response_status=200,
                )
            )
            session.flush()
            return _goal_from_row(goal)

    def enter_classroom(
        self,
        goal_id: str,
        owner_user_id: str,
        idempotency_key: str,
        *,
        curriculum_version: str | None = None,
        business_version: int = 0,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        assert_goal_writes_enabled()
        from app.modules.classroom.adapters.pg_uow import PgClassroomV2Store
        from app.modules.classroom.application.accept_run import create_thread
        from app.modules.classroom.contracts import CreateThreadCommand

        factory = _require_factory()
        request_hash = hashlib.sha256(
            json.dumps(
                {
                    "goal_id": goal_id,
                    "curriculum_version": curriculum_version,
                    "business_version": business_version,
                    "thread_id": thread_id,
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        operation = "goals.classroom.enter"
        with factory.begin() as session:
            connection = session.connection()
            if connection.dialect.name == "sqlite":
                connection.exec_driver_sql("BEGIN")
            goal = session.scalar(
                select(LearningGoal)
                .where(LearningGoal.id == goal_id, LearningGoal.owner_user_id == owner_user_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if goal is None:
                raise KeyError(goal_id)
            _require_reconciled_goal(goal)
            if goal.lifecycle_status != "active" or goal.goal_phase not in {
                GoalPhase.confirmed.value,
                GoalPhase.studying.value,
            }:
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Goal cannot enter classroom in its current phase",
                    status_code=422,
                )
            replay = session.get(IdempotencyRecordRow, (owner_user_id, operation, idempotency_key))
            if replay is not None and (
                replay.resource_id != goal_id or replay.request_hash != request_hash
            ):
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key reused with different content",
                    status_code=409,
                )
            version = goal.confirmed_version
            expected_course = f"personal:{goal_id}:{version}"
            outline = (
                session.get(GoalSyllabusVersionRow, (goal_id, version))
                if version is not None
                else None
            )
            plan = goal.plan_json or {}
            if (
                version is None
                or goal.course_version_id != expected_course
                or outline is None
                or outline.owner_user_id != owner_user_id
                or parse_syllabus(outline.payload) is None
                or plan.get("plan_version") != version
                or plan.get("locked") is not True
                or plan.get("phase") != "locked"
                or (curriculum_version is not None and curriculum_version != expected_course)
            ):
                raise AppError(
                    code="GOAL_NOT_CONFIRMED",
                    message="Goal has no matching confirmed curriculum",
                    status_code=422,
                )
            uow = PgClassroomV2Store(factory).begin_in_session(session)
            existing = uow.find_thread_by_goal(owner_user_id=owner_user_id, goal_id=goal_id)
            if goal.goal_phase == GoalPhase.studying.value and existing is None:
                raise AppError(
                    code="CLASSROOM_THREAD_MISSING",
                    message="Studying goal has no classroom thread",
                    status_code=409,
                )
            if existing is not None and (
                existing.curriculum_version != expected_course
                or (thread_id is not None and thread_id != existing.thread_id)
            ):
                raise AppError(
                    code="VERSION_CONFLICT",
                    message="Classroom thread does not match confirmed goal",
                    status_code=409,
                )
            if replay is not None:
                return dict(replay.response_body or {})
            view = create_thread(
                uow,
                owner_user_id=owner_user_id,
                command=CreateThreadCommand(
                    goal_id=goal_id,
                    curriculum_version=expected_course,
                    business_version=business_version,
                ),
                thread_id=thread_id,
            )
            if goal.classroom_thread_id not in {None, view.thread_id}:
                raise AppError(
                    code="VERSION_CONFLICT",
                    message="Goal classroom binding has changed",
                    status_code=409,
                )
            goal.goal_phase = GoalPhase.studying.value
            goal.classroom_thread_id = view.thread_id
            if goal.classroom_started_at is None:
                goal.classroom_started_at = datetime.now(UTC)
            goal.updated_at = datetime.now(UTC)
            response = {
                "goal_id": goal_id,
                "goal_phase": GoalPhase.studying.value,
                "thread_id": view.thread_id,
                "curriculum_version": view.curriculum_version,
                "business_version": view.business_version,
                "active_run_id": view.active_run_id,
                "event_head": view.event_head,
            }
            session.add(
                IdempotencyRecordRow(
                    owner_user_id=owner_user_id,
                    operation=operation,
                    key=idempotency_key,
                    normalized_client_key=idempotency_key,
                    request_hash=request_hash,
                    route="POST /goals/{goal_id}/classroom/enter",
                    resource_id=goal_id,
                    response_status=200,
                    response_body=response,
                )
            )
            return response

    def put(self, goal: GoalEntity) -> GoalEntity:
        assert_goal_writes_enabled()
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
            else:
                _require_reconciled_goal(row)
                if row.goal_phase in {
                    GoalPhase.completed.value,
                    GoalPhase.archived.value,
                }:
                    raise AppError(
                        code="STATE_TRANSITION_DENIED",
                        message="Completed and archived goals are read-only",
                        status_code=422,
                    )
            if goal.status == GoalStatus.archived:
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Archive a completed goal through the archive operation",
                    status_code=422,
                )
            row.owner_user_id = goal.owner_user_id
            row.raw_text = goal.raw_text
            row.status = (
                goal.status.value if isinstance(goal.status, GoalStatus) else str(goal.status)
            )
            row.goal_phase = phase_from_legacy_status(
                GoalStatus(row.status), GoalPhase(row.goal_phase or goal.goal_phase)
            ).value
            row.course_version_id = goal.course_version_id
            row.parsed_fields = dict(goal.parsed_fields)
            row.plan_json = dict(goal.plan_json) if goal.plan_json is not None else None
            row.diagnostic_json = (
                dict(goal.diagnostic_json) if goal.diagnostic_json is not None else None
            )
            row.quota_policy = dict(goal.quota_policy) if goal.quota_policy is not None else None
            row.confirmed_version = goal.confirmed_version
            _persist_syllabus_version(session, goal, row)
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
                    raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
                session.commit()
                return _goal_from_row(existing_goal), False

            goal_row = LearningGoal(
                id=goal.id,
                owner_user_id=goal.owner_user_id,
                raw_text=goal.raw_text,
                status=goal.status.value
                if isinstance(goal.status, GoalStatus)
                else str(goal.status),
                goal_phase=phase_from_legacy_status(goal.status, goal.goal_phase).value,
                migration_status="ready",
                course_version_id=goal.course_version_id,
                parsed_fields=dict(goal.parsed_fields),
                plan_json=dict(goal.plan_json) if goal.plan_json is not None else None,
                diagnostic_json=(
                    dict(goal.diagnostic_json) if goal.diagnostic_json is not None else None
                ),
                quota_policy=(dict(goal.quota_policy) if goal.quota_policy is not None else None),
                current_draft_version=goal.current_draft_version,
                confirmed_version=goal.confirmed_version,
                classroom_started_at=goal.classroom_started_at,
                classroom_thread_id=goal.classroom_thread_id,
                lifecycle_status="active",
                fencing_version=goal.fencing_version,
                deletion_request_id=goal.deletion_request_id,
                created_at=goal.created_at,
                updated_at=goal.updated_at,
            )
            session.add(goal_row)
            _persist_syllabus_version(session, goal, goal_row)
            run_id = f"run_{secrets.token_urlsafe(16)}"
            turn_id = f"turn_{secrets.token_urlsafe(16)}"
            initial_topic = assess_topic(goal.raw_text)
            session.add(
                GoalConversationStateRow(
                    goal_id=goal.id,
                    owner_user_id=goal.owner_user_id,
                    composer="",
                    composer_revision=0,
                    clarification_count=1,
                    adjustment_count=0,
                    topic_completion_count=0,
                    topic_assessment="known" if initial_topic is not None else "absent",
                    topic_name=initial_topic.name if initial_topic is not None else None,
                    topic_source_snippet=(
                        initial_topic.source_snippet if initial_topic is not None else None
                    ),
                    topic_source_turn_id=turn_id if initial_topic is not None else None,
                    topic_extractor_version=(
                        initial_topic.extractor_version if initial_topic is not None else None
                    ),
                    agent_phase="opening",
                    in_flight_run_id=run_id,
                )
            )
            session.add(
                GoalConversationTurnRow(
                    turn_id=turn_id,
                    goal_id=goal.id,
                    owner_user_id=goal.owner_user_id,
                    seq=1,
                    request_id=record.key,
                    route=record.route,
                    idempotency_key=record.key,
                    request_hash=record.request_hash,
                    run_id=run_id,
                    role="user",
                    kind="initial",
                    content=goal.raw_text,
                    quota_kind="clarification",
                    accepted_clarification_count=1,
                    accepted_adjustment_count=0,
                    accepted_at=goal.created_at,
                    result_status="accepted",
                )
            )
            session.add(
                GoalConversationRunRow(
                    run_id=run_id,
                    goal_id=goal.id,
                    owner_user_id=goal.owner_user_id,
                    turn_id=turn_id,
                    kind="initial",
                    status="pending",
                    fencing_version=goal.fencing_version,
                    accepted_at=goal.created_at,
                )
            )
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

    def get_syllabus_version(
        self, goal_id: str, owner_user_id: str, version: int
    ) -> dict[str, Any] | None:
        factory = _require_factory()
        with factory() as session:
            row = session.scalar(
                select(GoalSyllabusVersionRow).where(
                    GoalSyllabusVersionRow.goal_id == goal_id,
                    GoalSyllabusVersionRow.owner_user_id == owner_user_id,
                    GoalSyllabusVersionRow.version == version,
                )
            )
            return deepcopy(row.payload) if row is not None else None

    def get_creation_session(
        self, goal_id: str, owner_user_id: str, limit: int = 50, before_seq: int | None = None
    ) -> dict[str, Any] | None:
        factory = _require_factory()
        with factory() as session:
            state = session.scalar(
                select(GoalConversationStateRow).where(
                    GoalConversationStateRow.goal_id == goal_id,
                    GoalConversationStateRow.owner_user_id == owner_user_id,
                )
            )
            if state is None:
                return None
            query = select(GoalConversationTurnRow).where(
                GoalConversationTurnRow.goal_id == goal_id,
                GoalConversationTurnRow.owner_user_id == owner_user_id,
            )
            if before_seq is not None:
                query = query.where(GoalConversationTurnRow.seq < before_seq)
            turns = session.scalars(
                query.order_by(GoalConversationTurnRow.seq.desc()).limit(limit + 1)
            ).all()
            has_more = len(turns) > limit
            page = list(reversed(turns[:limit]))
            return _creation_session_payload(
                state,
                page,
                next_before_seq=page[0].seq if has_more else None,
            )

    def save_creation_composer(
        self, goal_id: str, owner_user_id: str, composer: str, expected_revision: int
    ) -> dict[str, Any]:
        factory = _require_factory()
        with factory() as session:
            goal = session.scalar(
                select(LearningGoal)
                .where(
                    LearningGoal.id == goal_id,
                    LearningGoal.owner_user_id == owner_user_id,
                )
                .with_for_update()
            )
            state = session.scalar(
                select(GoalConversationStateRow)
                .where(
                    GoalConversationStateRow.goal_id == goal_id,
                    GoalConversationStateRow.owner_user_id == owner_user_id,
                )
                .with_for_update()
            )
            if goal is None or state is None:
                raise KeyError(goal_id)
            _require_reconciled_goal(goal)
            if (
                goal.lifecycle_status != "active"
                or goal.goal_phase != GoalPhase.pending_confirmation.value
            ):
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Creation session is read-only",
                    status_code=422,
                )
            if state.composer_revision != expected_revision:
                raise AppError(
                    code="VERSION_CONFLICT",
                    message="Composer revision changed",
                    status_code=409,
                    details={"current_revision": state.composer_revision},
                )
            state.composer = composer
            state.composer_revision += 1
            session.commit()
            turns = session.scalars(
                select(GoalConversationTurnRow)
                .where(
                    GoalConversationTurnRow.goal_id == goal_id,
                    GoalConversationTurnRow.owner_user_id == owner_user_id,
                )
                .order_by(GoalConversationTurnRow.seq)
            ).all()
            return _creation_session_payload(state, turns)

    def accept_conversation_turn(
        self,
        goal_id: str,
        owner_user_id: str,
        kind: str,
        content: str,
        route: str,
        idempotency_key: str,
        request_hash: str,
        retry_of_request_id: str | None = None,
    ) -> dict[str, Any]:
        factory = _require_factory()
        session: Session = factory()
        try:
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
            _require_reconciled_goal(goal)
            existing = session.scalar(
                select(GoalConversationTurnRow).where(
                    GoalConversationTurnRow.owner_user_id == owner_user_id,
                    GoalConversationTurnRow.route == route,
                    GoalConversationTurnRow.idempotency_key == idempotency_key,
                )
            )
            if existing is not None:
                if existing.goal_id != goal_id or existing.request_hash != request_hash:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency-Key reused with different content",
                        status_code=409,
                    )
                return _conversation_acceptance(existing)
            state = session.scalar(
                select(GoalConversationStateRow)
                .where(
                    GoalConversationStateRow.goal_id == goal_id,
                    GoalConversationStateRow.owner_user_id == owner_user_id,
                )
                .with_for_update()
            )
            if state is None:
                raise AppError(
                    code="QUOTA_RECONCILIATION_REQUIRED",
                    message="Goal conversation requires reconciliation",
                    status_code=409,
                )
            if (
                goal.lifecycle_status != "active"
                or goal.goal_phase != GoalPhase.pending_confirmation.value
            ):
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Goal conversation is read-only",
                    status_code=422,
                )
            if state.in_flight_run_id is not None:
                raise AppError(
                    code="RUN_IN_FLIGHT", message="Agent run in progress", status_code=409
                )
            _check_conversation_quota(
                _goal_from_row(goal),
                {
                    "clarification_count": state.clarification_count,
                    "adjustment_count": state.adjustment_count,
                    "agent_phase": state.agent_phase,
                    "topic_name": state.topic_name,
                    "last_error_code": state.last_error_code,
                    "last_failed_generation_request_id": (state.last_failed_generation_request_id),
                },
                kind,
                retry_of_request_id,
            )
            if kind == "clarification":
                state.clarification_count += 1
            elif kind in {"outline_adjustment", "regenerate"}:
                state.adjustment_count += 1
            turn_id = f"turn_{secrets.token_urlsafe(16)}"
            run_id = f"run_{secrets.token_urlsafe(16)}"
            candidate = assess_topic(content) if kind == "clarification" else None
            if kind == "clarification":
                state.last_failed_generation_request_id = None
            if candidate is not None:
                state.topic_assessment = "known"
                state.topic_name = candidate.name
                state.topic_source_snippet = candidate.source_snippet
                state.topic_source_turn_id = turn_id
                state.topic_extractor_version = candidate.extractor_version
            next_seq = (
                session.scalar(
                    select(func.max(GoalConversationTurnRow.seq)).where(
                        GoalConversationTurnRow.goal_id == goal_id
                    )
                )
                or 0
            ) + 1
            turn = GoalConversationTurnRow(
                turn_id=turn_id,
                owner_user_id=owner_user_id,
                goal_id=goal_id,
                seq=next_seq,
                request_id=idempotency_key,
                route=route,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                retry_of_request_id=retry_of_request_id,
                run_id=run_id,
                role="user",
                kind=kind,
                content=content,
                quota_kind=(
                    "clarification"
                    if kind == "clarification"
                    else "adjustment"
                    if kind in {"outline_adjustment", "regenerate"}
                    else None
                ),
                accepted_clarification_count=state.clarification_count,
                accepted_adjustment_count=state.adjustment_count,
                accepted_at=datetime.now(UTC),
                result_status="accepted",
            )
            session.add(turn)
            state.in_flight_run_id = run_id
            state.agent_phase = "reply_pending"
            session.add(
                GoalConversationRunRow(
                    run_id=run_id,
                    goal_id=goal_id,
                    owner_user_id=owner_user_id,
                    turn_id=turn_id,
                    kind=kind,
                    status="pending",
                    fencing_version=goal.fencing_version,
                    draft_base_version=goal.current_draft_version,
                )
            )
            session.commit()
            return _conversation_acceptance(turn)
        except IntegrityError:
            session.rollback()
            with factory() as replay_session:
                existing = replay_session.scalar(
                    select(GoalConversationTurnRow).where(
                        GoalConversationTurnRow.owner_user_id == owner_user_id,
                        GoalConversationTurnRow.route == route,
                        GoalConversationTurnRow.idempotency_key == idempotency_key,
                    )
                )
                if existing is None:
                    raise
                if existing.goal_id != goal_id or existing.request_hash != request_hash:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency-Key reused with different content",
                        status_code=409,
                    ) from None
                return _conversation_acceptance(existing)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def accept_topic_completion(
        self,
        goal_id: str,
        owner_user_id: str,
        content: str,
        candidate: TopicCandidate,
        route: str,
        idempotency_key: str,
        request_hash: str,
    ) -> dict[str, Any]:
        factory = _require_factory()
        session: Session = factory()
        try:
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
            existing = session.scalar(
                select(GoalConversationTurnRow).where(
                    GoalConversationTurnRow.owner_user_id == owner_user_id,
                    GoalConversationTurnRow.route == route,
                    GoalConversationTurnRow.idempotency_key == idempotency_key,
                )
            )
            if existing is not None:
                if existing.goal_id != goal_id or existing.request_hash != request_hash:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency-Key reused with different content",
                        status_code=409,
                    )
                return _topic_completion_acceptance(existing)
            state = session.scalar(
                select(GoalConversationStateRow)
                .where(
                    GoalConversationStateRow.goal_id == goal_id,
                    GoalConversationStateRow.owner_user_id == owner_user_id,
                )
                .with_for_update()
            )
            if state is None:
                raise AppError(
                    code="QUOTA_RECONCILIATION_REQUIRED",
                    message="Goal conversation requires reconciliation",
                    status_code=409,
                )
            _check_topic_completion_eligibility(
                _goal_from_row(goal),
                {
                    "in_flight_run_id": state.in_flight_run_id,
                    "topic_completion_count": state.topic_completion_count,
                    "clarification_count": state.clarification_count,
                    "topic_assessment": state.topic_assessment,
                },
            )
            turn_id = f"turn_{secrets.token_urlsafe(16)}"
            next_seq = (
                session.scalar(
                    select(func.max(GoalConversationTurnRow.seq)).where(
                        GoalConversationTurnRow.goal_id == goal_id
                    )
                )
                or 0
            ) + 1
            state.topic_completion_count += 1
            state.topic_assessment = "known"
            state.topic_name = candidate.name
            state.topic_source_snippet = candidate.source_snippet
            state.topic_source_turn_id = turn_id
            state.topic_extractor_version = candidate.extractor_version
            state.agent_phase = "ready_to_generate"
            state.last_error_code = None
            state.last_failed_generation_request_id = None
            turn = GoalConversationTurnRow(
                turn_id=turn_id,
                owner_user_id=owner_user_id,
                goal_id=goal_id,
                seq=next_seq,
                request_id=idempotency_key,
                route=route,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                role="user",
                kind="topic_completion",
                content=content,
                quota_kind="topic_completion",
                accepted_clarification_count=state.clarification_count,
                accepted_adjustment_count=state.adjustment_count,
                accepted_topic_completion_count=state.topic_completion_count,
                topic_name=candidate.name,
                topic_source_snippet=candidate.source_snippet,
                topic_extractor_version=candidate.extractor_version,
                accepted_at=datetime.now(UTC),
                result_status="accepted",
            )
            session.add(turn)
            session.commit()
            return _topic_completion_acceptance(turn)
        except IntegrityError:
            session.rollback()
            with factory() as replay_session:
                existing = replay_session.scalar(
                    select(GoalConversationTurnRow).where(
                        GoalConversationTurnRow.owner_user_id == owner_user_id,
                        GoalConversationTurnRow.route == route,
                        GoalConversationTurnRow.idempotency_key == idempotency_key,
                    )
                )
                if existing is None:
                    raise
                if existing.goal_id != goal_id or existing.request_hash != request_hash:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency-Key reused with different content",
                        status_code=409,
                    ) from None
                return _topic_completion_acceptance(existing)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def confirm_syllabus(
        self,
        goal_id: str,
        owner_user_id: str,
        expected_version: int,
        idempotency_key: str,
        request_hash: str,
    ) -> dict[str, Any]:
        factory = _require_factory()
        session: Session = factory()
        operation = "goals.syllabus.confirm"
        try:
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
            _require_reconciled_goal(goal)
            replay = session.get(IdempotencyRecordRow, (owner_user_id, operation, idempotency_key))
            if replay is not None:
                if replay.resource_id != goal_id or replay.request_hash != request_hash:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency-Key reused with different content",
                        status_code=409,
                    )
                return dict(replay.response_body or {})
            state = session.scalar(
                select(GoalConversationStateRow)
                .where(
                    GoalConversationStateRow.goal_id == goal_id,
                    GoalConversationStateRow.owner_user_id == owner_user_id,
                )
                .with_for_update()
            )
            if (
                goal.lifecycle_status != "active"
                or goal.goal_phase != GoalPhase.pending_confirmation.value
                or state is None
            ):
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Goal is not awaiting confirmation",
                    status_code=422,
                )
            if state.in_flight_run_id is not None:
                raise AppError(
                    code="RUN_IN_FLIGHT", message="Agent run in progress", status_code=409
                )
            if goal.current_draft_version != expected_version:
                raise AppError(
                    code="VERSION_CONFLICT",
                    message="Outline version has changed",
                    status_code=409,
                )
            version = session.get(GoalSyllabusVersionRow, (goal_id, expected_version))
            validated = parse_syllabus(
                version.payload
                if version is not None and version.owner_user_id == owner_user_id
                else None
            )
            if validated is None:
                raise AppError(
                    code="INVALID_SYLLABUS",
                    message="Outline is not confirmable",
                    status_code=422,
                )
            goal.status = GoalStatus.active.value
            goal.goal_phase = GoalPhase.confirmed.value
            goal.confirmed_version = expected_version
            goal.course_version_id = f"personal:{goal_id}:{expected_version}"
            goal.plan_json = {
                **(goal.plan_json or {}),
                "draft": validated.model_dump(mode="json"),
                "plan_version": expected_version,
                "phase": "locked",
                "locked": True,
                "current_node_id": validated.nodes[0].node_id,
            }
            goal.updated_at = datetime.now(UTC)
            response = {
                "goal_id": goal_id,
                "goal_phase": GoalPhase.confirmed.value,
                "confirmed_version": expected_version,
                "course_version_id": goal.course_version_id,
            }
            session.add(
                IdempotencyRecordRow(
                    owner_user_id=owner_user_id,
                    operation=operation,
                    key=idempotency_key,
                    normalized_client_key=idempotency_key,
                    request_hash=request_hash,
                    route="POST /goals/{goal_id}/syllabus/confirm",
                    resource_id=goal_id,
                    response_status=200,
                    response_body=response,
                )
            )
            session.commit()
            return response
        except IntegrityError:
            session.rollback()
            with factory() as replay_session:
                replay = replay_session.get(
                    IdempotencyRecordRow, (owner_user_id, operation, idempotency_key)
                )
                if replay is None:
                    raise
                if replay.resource_id != goal_id or replay.request_hash != request_hash:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency-Key reused with different content",
                        status_code=409,
                    ) from None
                return dict(replay.response_body or {})
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def finish_conversation_run(
        self,
        run_id: str,
        owner_user_id: str,
        assistant_message: str,
        current_question: str | None,
        ready_to_generate: bool,
        lease_token: str | None = None,
        draft_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        factory = _require_factory()
        session: Session = factory()
        try:
            run = session.scalar(
                select(GoalConversationRunRow)
                .where(
                    GoalConversationRunRow.run_id == run_id,
                    GoalConversationRunRow.owner_user_id == owner_user_id,
                )
                .with_for_update()
            )
            if run is None:
                raise KeyError(run_id)
            goal = session.scalar(
                select(LearningGoal).where(LearningGoal.id == run.goal_id).with_for_update()
            )
            state = session.scalar(
                select(GoalConversationStateRow)
                .where(GoalConversationStateRow.goal_id == run.goal_id)
                .with_for_update()
            )
            if goal is None or state is None:
                raise KeyError(run.goal_id)
            if run.status == "succeeded":
                existing = session.scalar(
                    select(GoalConversationTurnRow).where(
                        GoalConversationTurnRow.run_id == run_id,
                        GoalConversationTurnRow.role == "assistant",
                    )
                )
                if existing is None:
                    raise AppError(
                        code="RUN_IN_FLIGHT", message="Run result is unavailable", status_code=409
                    )
                return _conversation_turn_payload(existing)
            if run.status == "running" and run.lease_token != lease_token:
                raise AppError(code="RUN_IN_FLIGHT", message="Run lease changed", status_code=409)
            if (
                goal.lifecycle_status != "active"
                or goal.goal_phase != GoalPhase.pending_confirmation.value
                or goal.fencing_version != run.fencing_version
                or state.in_flight_run_id != run_id
            ):
                raise AppError(
                    code="RUN_IN_FLIGHT", message="Run is no longer writable", status_code=409
                )
            if draft_payload is not None:
                if run.kind not in {"generate_initial", "regenerate", "outline_adjustment"}:
                    raise AppError(
                        code="STATE_TRANSITION_DENIED",
                        message="Run cannot save an outline",
                        status_code=422,
                    )
                if goal.current_draft_version != run.draft_base_version:
                    raise AppError(
                        code="VERSION_CONFLICT", message="Outline version changed", status_code=409
                    )
                if run.kind == "generate_initial" and run.draft_base_version is not None:
                    raise AppError(
                        code="VERSION_CONFLICT",
                        message="Initial outline already exists",
                        status_code=409,
                    )
                if run.kind != "generate_initial" and run.draft_base_version is None:
                    raise AppError(
                        code="VERSION_CONFLICT",
                        message="Outline version is missing",
                        status_code=409,
                    )
                next_version = (run.draft_base_version or 0) + 1
                draft = versioned_syllabus_payload(draft_payload, next_version)
                plan = deepcopy(goal.plan_json or {})
                plan.update(
                    {"draft": draft, "plan_version": next_version, "phase": "awaiting_confirmation"}
                )
                updated_goal = _goal_from_row(goal)
                updated_goal.plan_json = plan
                goal.plan_json = plan
                _persist_syllabus_version(session, updated_goal, goal)
            message = (
                with_clarification_warning(
                    assistant_message, goal.quota_policy, state.clarification_count
                )
                if run.kind in {"initial", "clarification"}
                else assistant_message
            )
            next_seq = (
                session.scalar(
                    select(func.max(GoalConversationTurnRow.seq)).where(
                        GoalConversationTurnRow.goal_id == goal.id
                    )
                )
                or 0
            ) + 1
            reply = GoalConversationTurnRow(
                turn_id=f"turn_{secrets.token_urlsafe(16)}",
                owner_user_id=owner_user_id,
                goal_id=goal.id,
                seq=next_seq,
                request_id=run_id,
                run_id=run_id,
                role="assistant",
                kind="reply",
                content=message,
                accepted_at=datetime.now(UTC),
                result_status="completed",
            )
            session.add(reply)
            state.in_flight_run_id = None
            state.agent_phase = (
                "outline_ready"
                if draft_payload is not None
                else "ready_to_generate"
                if ready_to_generate
                else "clarifying"
            )
            state.current_question = current_question
            state.last_error_code = None
            if run.kind == "generate_initial":
                state.last_failed_generation_request_id = None
            run.status = "succeeded"
            session.commit()
            return _conversation_turn_payload(reply)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def claim_next_conversation_run(
        self, worker_id: str, lease_seconds: int
    ) -> dict[str, Any] | None:
        assert_goal_writes_enabled()
        factory = _require_factory()
        session: Session = factory()
        try:
            if session.get_bind().dialect.name == "postgresql":
                from sqlalchemy import text

                row = session.execute(
                    text("SELECT * FROM claim_goal_conversation_run(:worker, :seconds)"),
                    {"worker": worker_id, "seconds": lease_seconds},
                ).mappings().first()
                assert_goal_writes_enabled()
                session.commit()
                return dict(row) if row is not None else None
            now = datetime.now(UTC)
            candidates = session.scalars(
                select(GoalConversationRunRow)
                .where(
                    or_(
                        GoalConversationRunRow.status == "pending",
                        and_(
                            GoalConversationRunRow.status == "running",
                            GoalConversationRunRow.lease_expires_at <= now,
                        ),
                    )
                )
                .order_by(GoalConversationRunRow.accepted_at)
                .limit(32)
                .with_for_update(skip_locked=True)
            ).all()
            for run in candidates:
                goal = session.scalar(
                    select(LearningGoal).where(LearningGoal.id == run.goal_id).with_for_update()
                )
                if (
                    goal is None
                    or goal.lifecycle_status != "active"
                    or goal.goal_phase != GoalPhase.pending_confirmation.value
                    or goal.fencing_version != run.fencing_version
                ):
                    run.status = "cancelled"
                    continue
                run.status = "running"
                run.lease_owner = worker_id
                run.lease_token = secrets.token_urlsafe(16)
                run.lease_expires_at = now + timedelta(seconds=lease_seconds)
                result = {
                    "run_id": run.run_id,
                    "goal_id": run.goal_id,
                    "owner_user_id": run.owner_user_id,
                    "turn_id": run.turn_id,
                    "kind": run.kind,
                    "fencing_version": run.fencing_version,
                    "lease_token": run.lease_token,
                }
                session.commit()
                return result
            session.commit()
            return None
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def fail_conversation_run(
        self, run_id: str, owner_user_id: str, lease_token: str, error_code: str
    ) -> None:
        factory = _require_factory()
        session: Session = factory()
        try:
            run = session.scalar(
                select(GoalConversationRunRow)
                .where(
                    GoalConversationRunRow.run_id == run_id,
                    GoalConversationRunRow.owner_user_id == owner_user_id,
                )
                .with_for_update()
            )
            if run is None:
                raise KeyError(run_id)
            goal = session.scalar(
                select(LearningGoal).where(LearningGoal.id == run.goal_id).with_for_update()
            )
            state = session.scalar(
                select(GoalConversationStateRow)
                .where(GoalConversationStateRow.goal_id == run.goal_id)
                .with_for_update()
            )
            if goal is None or state is None:
                raise KeyError(run.goal_id)
            if (
                run.status != "running"
                or run.lease_token != lease_token
                or state.in_flight_run_id != run_id
                or goal.lifecycle_status != "active"
                or goal.goal_phase != GoalPhase.pending_confirmation.value
                or goal.fencing_version != run.fencing_version
            ):
                raise AppError(
                    code="RUN_IN_FLIGHT", message="Run is no longer writable", status_code=409
                )
            run.status = "failed"
            run.last_error_code = error_code
            state.in_flight_run_id = None
            state.agent_phase = "error"
            state.last_error_code = error_code
            if run.kind == "generate_initial" and goal.current_draft_version is None:
                source_turn = session.get(GoalConversationTurnRow, run.turn_id)
                state.last_failed_generation_request_id = (
                    source_turn.request_id if source_turn is not None else None
                )
            session.commit()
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
                    LearningGoal.lifecycle_status.in_(("active", "deleting", "soft_deleted")),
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
            existing = session.scalar(
                select(GoalDeletionRequest).where(
                    GoalDeletionRequest.owner_user_id == owner_user_id,
                    GoalDeletionRequest.idempotency_key == key,
                )
            )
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
            _require_reconciled_goal(goal)
            if goal.lifecycle_status != "active":
                raise RuntimeError("goal deletion already in progress")
            if goal.goal_phase not in {
                GoalPhase.pending_confirmation.value,
                GoalPhase.confirmed.value,
                GoalPhase.completed.value,
            }:
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Goal cannot be deleted in its current phase",
                    status_code=422,
                )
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
            row = session.scalar(
                select(GoalDeletionRequest).where(
                    GoalDeletionRequest.request_id == request_id,
                    GoalDeletionRequest.owner_user_id == owner_user_id,
                )
            )
            return _deletion_from_row(row) if row else None
        finally:
            session.close()

    def get_deletion_by_key(self, owner_user_id: str, key: str) -> DeletionRequest | None:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.scalar(
                select(GoalDeletionRequest).where(
                    GoalDeletionRequest.owner_user_id == owner_user_id,
                    GoalDeletionRequest.idempotency_key == key,
                )
            )
            return _deletion_from_row(row) if row else None
        finally:
            session.close()

    def delete_goal(self, goal_id: str, owner_user_id: str) -> bool:
        factory = _require_factory()
        session: Session = factory()
        try:
            row = session.scalar(
                select(LearningGoal)
                .where(
                    LearningGoal.id == goal_id,
                    LearningGoal.owner_user_id == owner_user_id,
                )
                .with_for_update()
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

            _deletion_resources(session, goal_id, owner_user_id)
            row.goal_phase = GoalPhase.deleted.value
            row.lifecycle_status = "soft_deleted"
            row.deleted_at = datetime.now(UTC)
            request.status = "deleted"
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
                delete(IdempotencyRecordRow).where(IdempotencyRecordRow.route.like("%/goals%"))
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


def _creation_session_payload(
    state: GoalConversationStateRow,
    turns: Sequence[GoalConversationTurnRow],
    next_before_seq: int | None = None,
) -> dict[str, Any]:
    return {
        "goal_id": state.goal_id,
        "owner_user_id": state.owner_user_id,
        "composer": state.composer,
        "composer_revision": state.composer_revision,
        "clarification_count": state.clarification_count,
        "adjustment_count": state.adjustment_count,
        "topic_completion_count": state.topic_completion_count,
        "topic_assessment": state.topic_assessment,
        "topic_name": state.topic_name,
        "topic_source_snippet": state.topic_source_snippet,
        "topic_source_turn_id": state.topic_source_turn_id,
        "topic_extractor_version": state.topic_extractor_version,
        "current_question": state.current_question,
        "agent_phase": state.agent_phase,
        "in_flight_run_id": state.in_flight_run_id,
        "last_error_code": state.last_error_code,
        "last_failed_generation_request_id": state.last_failed_generation_request_id,
        "next_before_seq": next_before_seq,
        "turns": [_conversation_turn_payload(turn) for turn in turns],
    }


def _conversation_acceptance(turn: GoalConversationTurnRow) -> dict[str, Any]:
    return {
        "turn_id": turn.turn_id,
        "run_id": turn.run_id,
        "result_status": turn.result_status,
        "clarification_count": turn.accepted_clarification_count,
        "adjustment_count": turn.accepted_adjustment_count,
    }


def _topic_completion_acceptance(turn: GoalConversationTurnRow) -> dict[str, Any]:
    return {
        "goal_id": turn.goal_id,
        "turn_id": turn.turn_id,
        "result_status": turn.result_status,
        "topic_name": turn.topic_name,
        "source_snippet": turn.topic_source_snippet,
        "extractor_version": turn.topic_extractor_version,
        "topic_completion_count": turn.accepted_topic_completion_count,
    }


def _conversation_turn_payload(turn: GoalConversationTurnRow) -> dict[str, Any]:
    return {
        "turn_id": turn.turn_id,
        "goal_id": turn.goal_id,
        "seq": turn.seq,
        "request_id": turn.request_id,
        "role": turn.role,
        "kind": turn.kind,
        "content": turn.content,
        "quota_kind": turn.quota_kind,
        "accepted_at": _as_utc(turn.accepted_at),
        "result_status": turn.result_status,
    }


def _persist_syllabus_version(session: Session, goal: GoalEntity, row: LearningGoal) -> None:
    doc = goal.plan_json or {}
    draft = parse_syllabus(doc.get("draft"))
    if draft is None:
        return
    if doc.get("plan_version") != draft.version:
        raise AppError(
            code="VERSION_CONFLICT",
            message="Draft version does not match plan version",
            status_code=409,
        )
    payload = draft.model_dump(mode="json")
    existing = session.get(GoalSyllabusVersionRow, (goal.id, draft.version))
    if existing is not None:
        if existing.owner_user_id != goal.owner_user_id or existing.payload != payload:
            raise AppError(
                code="VERSION_CONFLICT",
                message="Syllabus version is immutable",
                status_code=409,
            )
    else:
        latest = session.scalar(
            select(func.max(GoalSyllabusVersionRow.version)).where(
                GoalSyllabusVersionRow.goal_id == goal.id
            )
        )
        if latest is not None and draft.version != latest + 1:
            raise AppError(
                code="VERSION_CONFLICT",
                message="Syllabus version must advance by one",
                status_code=409,
            )
        session.add(
            GoalSyllabusVersionRow(
                goal_id=goal.id,
                version=draft.version,
                owner_user_id=goal.owner_user_id,
                payload=payload,
            )
        )
        session.flush()
        for node in draft.nodes:
            session.add(
                GoalSyllabusNodeRow(
                    goal_id=goal.id,
                    version=draft.version,
                    node_id=node.node_id,
                    owner_user_id=goal.owner_user_id,
                    node_order=node.order,
                )
            )
    row.current_draft_version = draft.version


def _goal_from_row(row: LearningGoal) -> GoalEntity:
    return GoalEntity(
        id=row.id,
        owner_user_id=row.owner_user_id,
        raw_text=row.raw_text,
        status=GoalStatus(row.status),
        goal_phase=GoalPhase(row.goal_phase),
        course_version_id=row.course_version_id,
        parsed_fields=dict(row.parsed_fields or {}),
        plan_json=dict(row.plan_json) if row.plan_json is not None else None,
        diagnostic_json=(dict(row.diagnostic_json) if row.diagnostic_json is not None else None),
        quota_policy=dict(row.quota_policy) if row.quota_policy is not None else None,
        current_draft_version=row.current_draft_version,
        confirmed_version=row.confirmed_version,
        classroom_started_at=(
            _as_utc(row.classroom_started_at) if row.classroom_started_at else None
        ),
        classroom_thread_id=row.classroom_thread_id,
        lifecycle_status=row.lifecycle_status,
        fencing_version=int(row.fencing_version or 0),
        deletion_request_id=row.deletion_request_id,
        deleted_at=_as_utc(row.deleted_at) if row.deleted_at is not None else None,
        created_at=_as_utc(row.created_at),
        updated_at=_as_utc(row.updated_at),
    )


def _purge_idempotency(session: Session, ttl_seconds: int) -> None:
    cutoff = datetime.now(UTC).timestamp() - ttl_seconds
    cutoff_dt = datetime.fromtimestamp(cutoff, tz=UTC)
    session.execute(delete(IdempotencyRecordRow).where(IdempotencyRecordRow.created_at < cutoff_dt))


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
                select(ClassroomThreadRow).where(ClassroomThreadRow.owner_user_id == owner_user_id)
            ).all()
            return [_thread_from_row(r, _event_ids_for_thread(session, r.id)) for r in rows]
        finally:
            session.close()

    def delete_for_user(self, owner_user_id: str) -> int:
        factory = _require_factory()
        session: Session = factory()
        try:
            rows = session.scalars(
                select(ClassroomThreadRow).where(ClassroomThreadRow.owner_user_id == owner_user_id)
            ).all()
            thread_ids = [r.id for r in rows]
            for tid in thread_ids:
                session.execute(delete(LearningEventRow).where(LearningEventRow.thread_id == tid))
                session.execute(
                    delete(ClassroomCheckpoint).where(ClassroomCheckpoint.thread_id == tid)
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
            stmt = select(LearningEventRow).where(LearningEventRow.thread_id == thread_id)
            if before_seq is not None:
                stmt = stmt.where(LearningEventRow.seq < before_seq)
            stmt = stmt.order_by(LearningEventRow.seq.desc()).limit(limit + 1)
            rows = list(session.scalars(stmt).all())
            has_more = len(rows) > limit
            rows = list(reversed(rows[:limit]))
            return [_event_from_row(r) for r in rows], has_more
        finally:
            session.close()

    def list_events_after(self, thread_id: str, after_event_id: str | None) -> list[LearningEvent]:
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
        waiter: queue.Queue[LearningEvent] = queue.Queue(maxsize=SSE_SUBSCRIBER_QUEUE_SIZE)
        with self._lock:
            self._subscribers.setdefault(thread_id, []).append(waiter)
        return waiter

    def unsubscribe(self, thread_id: str, waiter: queue.Queue[LearningEvent]) -> None:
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

    def get_idempotency(self, owner_user_id: str, key: str) -> ClassroomIdempotencyRecord | None:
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

    def put_idempotency(self, record: ClassroomIdempotencyRecord) -> ClassroomIdempotencyRecord:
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
                delete(IdempotencyRecordRow).where(IdempotencyRecordRow.route.like("%classroom%"))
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
        thread.phase.value if isinstance(thread.phase, ClassroomPhase) else str(thread.phase)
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


def _thread_from_row(row: ClassroomThreadRow, event_ids: list[str]) -> ClassroomThread:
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
                delete(ClassroomCheckpoint).where(ClassroomCheckpoint.thread_id.in_(thread_ids))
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
