"""ORM models for MVP-5.1 minimum persistence set."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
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
    course_version_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    parsed_fields: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    plan_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    diagnostic_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    lifecycle_status: Mapped[str] = mapped_column(Text, nullable=False, default="active")
    fencing_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deletion_request_id: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)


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
