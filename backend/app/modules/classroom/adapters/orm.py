"""Classroom v2 ORM 模型（业务专属表；Alembic 经 ``app.adapters.db.models`` 注册）。

表：``agent_run``／``agent_attempt``／``classroom_event_journal``；
并对既有 ``classroom_thread`` 追加 v2 列（见迁移 0005）。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.adapters.db.base import Base, TimestampMixin


class AgentRunRow(Base, TimestampMixin):
    """Classroom Agent Run（方案 A §13.1／契约冻结 outcome／task_semantics）。"""

    __tablename__ = "agent_run"
    __table_args__ = (
        UniqueConstraint(
            "owner_user_id",
            "idempotency_key",
            name="uq_agent_run_owner_idempotency",
        ),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    thread_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    intent: Mapped[str] = mapped_column(Text, nullable=False)
    # explain_execution | general_tutor | explicit_help；控制命令可为 NULL
    task_semantics: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="queued")
    outcome: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_task_completed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    input_snapshot_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    context_refs: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    fixed_input: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    graph_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    policy_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    tool_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    active_attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    idempotency_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_hash: Mapped[str | None] = mapped_column(Text, nullable=True)


class AgentAttemptRow(Base, TimestampMixin):
    """Run attempt：租约／fencing（方案 A §13.2）。"""

    __tablename__ = "agent_attempt"
    __table_args__ = (
        UniqueConstraint("run_id", "attempt_no", name="uq_agent_attempt_run_no"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    run_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    worker_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    fencing_token: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    graph_thread_id: Mapped[str | None] = mapped_column(Text, nullable=True)


class ClassroomEventJournalRow(Base):
    """公共事件 journal（``classroom.events.v1``）；heartbeat 不推进 seq。"""

    __tablename__ = "classroom_event_journal"
    __table_args__ = (
        UniqueConstraint("thread_id", "seq", name="uq_classroom_event_journal_thread_seq"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    thread_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    run_id: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class ClassroomRunJobRow(Base, TimestampMixin):
    __tablename__ = "classroom_run_job"

    run_id: Mapped[str] = mapped_column(Text, primary_key=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="queued", index=True)
    worker_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fencing_token: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    side_effect_dispatched: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class ClassroomOutboxRow(Base):
    __tablename__ = "classroom_outbox"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    run_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_owner: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class AgentActionRow(Base, TimestampMixin):
    __tablename__ = "agent_action"
    __table_args__ = (
        UniqueConstraint("run_id", "semantic_slot", name="uq_agent_action_run_slot"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    run_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False)
    semantic_slot: Mapped[str] = mapped_column(Text, nullable=False)
    practice_id: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_id: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_hash: Mapped[str] = mapped_column(Text, nullable=False)
    parameter_hash: Mapped[str] = mapped_column(Text, nullable=False)
    resource_policy_version: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    execution_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    execution_audience: Mapped[str] = mapped_column(
        Text, nullable=False, default="sandbox-worker", server_default="sandbox-worker"
    )
    execution_nonce: Mapped[str | None] = mapped_column(Text, nullable=True)
    execution_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    result_idempotency_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    result_received_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AgentApprovalRow(Base, TimestampMixin):
    __tablename__ = "agent_approval"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    action_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    run_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False)
    actor_user_id: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_hash: Mapped[str] = mapped_column(Text, nullable=False)
    parameter_hash: Mapped[str] = mapped_column(Text, nullable=False)
    resource_policy_version: Mapped[str] = mapped_column(Text, nullable=False)
    business_version: Mapped[int] = mapped_column(Integer, nullable=False)
    curriculum_version: Mapped[str] = mapped_column(Text, nullable=False)
    authorization_version: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    decision_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    decision: Mapped[str | None] = mapped_column(Text, nullable=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
