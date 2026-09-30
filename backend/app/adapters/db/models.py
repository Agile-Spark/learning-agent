"""ORM models for MVP-5.1 minimum persistence set."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.adapters.db.base import Base, TimestampMixin


class UserAccount(Base, TimestampMixin):
    """Registered user (email + password hash). Spec 01 §3.1."""

    __tablename__ = "user_account"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    email: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    # NULL until new-user setup writes the first password. Empty string is not a password.
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    display_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="active")
    authorization_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    external_subject: Mapped[str | None] = mapped_column(Text, nullable=True)
    # MVP-5.5: backend | frontend | ai_application. Not learner_profile.role.
    tech_directions: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    # NULL = setup not finished. Rows that existed before this column are backfilled.
    setup_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class LearnerProfile(Base, TimestampMixin):
    """Learner profile projection (role + chat intake). Spec 02."""

    __tablename__ = "learner_profile"

    user_id: Mapped[str] = mapped_column(Text, primary_key=True)
    role: Mapped[str | None] = mapped_column(Text, nullable=True)
    custom_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    tech_basics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    preferences: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    socratic_dial_base: Mapped[str | None] = mapped_column(Text, nullable=True)
    profile_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    profile_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    chat_turns: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)


class LearningGoal(Base, TimestampMixin):
    """Learning goal aggregate. Spec 02."""

    __tablename__ = "learning_goal"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    goal_phase: Mapped[str] = mapped_column(Text, nullable=False, default="pending_confirmation")
    course_version_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    parsed_fields: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    plan_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    diagnostic_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    quota_policy: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    migration_status: Mapped[str] = mapped_column(Text, nullable=False, default="ready")
    current_draft_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confirmed_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    classroom_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    classroom_thread_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    lifecycle_status: Mapped[str] = mapped_column(Text, nullable=False, default="active")
    fencing_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deletion_request_id: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class GoalMigrationIssueRow(Base):
    __tablename__ = "goal_migration_issue"
    __table_args__ = (Index("ix_goal_migration_issue_owner", "owner_user_id"),)

    goal_id: Mapped[str] = mapped_column(Text, primary_key=True)
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False)
    disposition: Mapped[str] = mapped_column(Text, nullable=False, default="open")
    details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class GoalMigrationCheckpointRow(Base):
    __tablename__ = "goal_migration_checkpoint"
    __table_args__ = (Index("ix_goal_migration_checkpoint_owner", "owner_user_id"),)

    goal_id: Mapped[str] = mapped_column(Text, primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False)
    source_hash: Mapped[str] = mapped_column(Text, nullable=False)
    calculation_version: Mapped[str] = mapped_column(Text, nullable=False)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class GoalSyllabusVersionRow(Base):
    __tablename__ = "goal_syllabus_version"

    goal_id: Mapped[str] = mapped_column(Text, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    source_run_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class GoalSyllabusNodeRow(Base):
    __tablename__ = "goal_syllabus_node"
    __table_args__ = (
        ForeignKeyConstraint(
            ["goal_id", "version"],
            ["goal_syllabus_version.goal_id", "goal_syllabus_version.version"],
        ),
        UniqueConstraint("goal_id", "version", "node_order", name="uq_goal_syllabus_node_order"),
    )

    goal_id: Mapped[str] = mapped_column(Text, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    node_id: Mapped[str] = mapped_column(Text, primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    node_order: Mapped[int] = mapped_column(Integer, nullable=False)


class GoalConversationStateRow(Base):
    __tablename__ = "goal_conversation_state"

    goal_id: Mapped[str] = mapped_column(Text, primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    composer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    composer_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    clarification_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    adjustment_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    topic_completion_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    topic_assessment: Mapped[str] = mapped_column(Text, nullable=False, default="unknown")
    topic_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    topic_source_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    topic_source_turn_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    topic_extractor_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_question: Mapped[str | None] = mapped_column(Text, nullable=True)
    agent_phase: Mapped[str] = mapped_column(Text, nullable=False, default="opening")
    in_flight_run_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_failed_generation_request_id: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )


class GoalConversationTurnRow(Base):
    __tablename__ = "goal_conversation_turn"
    __table_args__ = (
        UniqueConstraint("goal_id", "seq", name="uq_goal_conversation_turn_seq"),
        UniqueConstraint(
            "owner_user_id", "route", "idempotency_key", name="uq_goal_conversation_request"
        ),
    )

    turn_id: Mapped[str] = mapped_column(Text, primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    goal_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    request_id: Mapped[str] = mapped_column(Text, nullable=False)
    route: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_of_request_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    run_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    quota_kind: Mapped[str | None] = mapped_column(Text, nullable=True)
    accepted_clarification_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    accepted_adjustment_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    accepted_topic_completion_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    topic_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    topic_source_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    topic_extractor_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    result_status: Mapped[str] = mapped_column(Text, nullable=False)


class GoalConversationRunRow(Base):
    __tablename__ = "goal_conversation_run"

    run_id: Mapped[str] = mapped_column(Text, primary_key=True)
    goal_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    turn_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    fencing_version: Mapped[int] = mapped_column(Integer, nullable=False)
    draft_base_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lease_owner: Mapped[str | None] = mapped_column(Text, nullable=True)
    lease_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_error_code: Mapped[str | None] = mapped_column(Text, nullable=True)


class GoalDeletionRequest(Base, TimestampMixin):
    """Durable goal deletion tombstone and idempotency state."""

    __tablename__ = "goal_deletion_request"
    __table_args__ = (
        UniqueConstraint(
            "owner_user_id", "idempotency_key", name="uq_goal_deletion_owner_key"
        ),
    )

    request_id: Mapped[str] = mapped_column(Text, primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    goal_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="processing")
    error_code: Mapped[str | None] = mapped_column(Text, nullable=True)


class GoalProfileRow(Base, TimestampMixin):
    """目标级画像快照及其材料游标。"""

    __tablename__ = "goal_profile"
    __table_args__ = (UniqueConstraint("user_id", "goal_id", name="uq_goal_profile_user_goal"),)

    user_id: Mapped[str] = mapped_column(Text, primary_key=True)
    goal_id: Mapped[str] = mapped_column(Text, primary_key=True)
    profile_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    source_user_profile_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_material_cursor: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="active")
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class GoalProfileMaterialRow(Base):
    __tablename__ = "goal_profile_material"
    __table_args__ = (
        UniqueConstraint(
            "goal_id", "material_id", "material_version", name="uq_goal_profile_material"
        ),
    )

    goal_id: Mapped[str] = mapped_column(Text, primary_key=True)
    material_id: Mapped[str] = mapped_column(Text, primary_key=True)
    material_version: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_type: Mapped[str] = mapped_column(Text, nullable=False)
    source_ref: Mapped[str] = mapped_column(Text, nullable=False)
    summary_hash: Mapped[str] = mapped_column(Text, nullable=False)
    visibility: Mapped[str] = mapped_column(Text, nullable=False, default="goal")


class ClassroomThreadRow(Base, TimestampMixin):
    """Classroom thread metadata. Spec 02."""

    __tablename__ = "classroom_thread"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    goal_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True, index=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    course_version_id: Mapped[str] = mapped_column(Text, nullable=False)
    phase: Mapped[str] = mapped_column(Text, nullable=False)
    current_node_id: Mapped[str] = mapped_column(Text, nullable=False)
    checkpoint_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    intensity: Mapped[str] = mapped_column(Text, nullable=False, default="hint")
    dial: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    script_level: Mapped[str] = mapped_column(Text, nullable=False, default="L0")
    same_level_attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    help_pending_retest: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # RELEASE-1.0 v2 extensions（迁移 0005；与 MVP 列并存）
    business_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active_run_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    event_head: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class LearningEventRow(Base):
    """Classroom learning event with ordered seq. Spec 02."""

    __tablename__ = "learning_event"
    __table_args__ = (
        UniqueConstraint("thread_id", "seq", name="uq_learning_event_thread_seq"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    thread_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class IdempotencyRecordRow(Base):
    """Write-path idempotency (goals + classroom). Spec 02; TTL ~24h."""

    __tablename__ = "idempotency_record"

    owner_user_id: Mapped[str] = mapped_column(Text, primary_key=True)
    operation: Mapped[str] = mapped_column(Text, primary_key=True)
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    normalized_client_key: Mapped[str] = mapped_column(Text, nullable=False, default="")
    request_hash: Mapped[str] = mapped_column(Text, nullable=False)
    route: Mapped[str] = mapped_column(Text, nullable=False)
    resource_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class ClassroomCheckpoint(Base):
    """LangGraph checkpoint blob. Spec 02 recommended In."""

    __tablename__ = "classroom_checkpoint"

    checkpoint_id: Mapped[str] = mapped_column(Text, primary_key=True)
    thread_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    graph_state: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    parent_checkpoint_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class DurableRecord(Base):
    """JSON documents that must survive process restart (MVP-5.4 T5)."""

    __tablename__ = "durable_record"

    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    doc_id: Mapped[str] = mapped_column(Text, primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    content: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


# RELEASE-1.0 Classroom v2 ORM（业务表在 modules；此处 re-export 供 Alembic 注册）
from app.modules.classroom.adapters.orm import (  # noqa: E402
    AgentActionRow,
    AgentApprovalRow,
    AgentAttemptRow,
    AgentRunRow,
    ClassroomEventJournalRow,
    ClassroomOutboxRow,
    ClassroomRunJobRow,
)

# dependency_job ORM：勿在此 re-export（避免 ``adapters.pg_uow``→orm→db.models 环导入）。
# Alembic／建表请 ``import app.modules.dependency_job.adapters.orm`` 侧载。

__all__ = [
    "UserAccount",
    "LearnerProfile",
    "LearningGoal",
    "GoalMigrationIssueRow",
    "GoalMigrationCheckpointRow",
    "GoalDeletionRequest",
    "GoalProfileRow",
    "GoalProfileMaterialRow",
    "ClassroomThreadRow",
    "LearningEventRow",
    "IdempotencyRecordRow",
    "ClassroomCheckpoint",
    "DurableRecord",
    "AgentRunRow",
    "AgentAttemptRow",
    "AgentActionRow",
    "AgentApprovalRow",
    "ClassroomEventJournalRow",
    "ClassroomOutboxRow",
    "ClassroomRunJobRow",
]
