"""依赖 Job／课纲权威 ORM。

表：``curriculum_resource``／``dependency_job``（OPS-C1 终名对齐）。

**勿** re-export 进 ``app.adapters.db.models``（环导入）。
Alembic／建表：``alembic/env.py`` 或测例侧载本模块即可。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.adapters.db.base import Base, TimestampMixin


class CurriculumResourceRow(Base, TimestampMixin):
    """课纲权威资源；``plan_version`` ≡ ``expected_resource_version`` 语义。"""

    __tablename__ = "curriculum_resource"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    plan_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    content_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    active_job_id: Mapped[str | None] = mapped_column(Text, nullable=True)


class DependencyJobRow(Base, TimestampMixin):
    """OPS-C1 依赖模型任务行。"""

    __tablename__ = "dependency_job"
    __table_args__ = (
        UniqueConstraint(
            "owner_user_id",
            "idempotency_key",
            name="uq_dependency_job_owner_idempotency",
        ),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    task_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)
    owner_user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    resource_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    input_snapshot_ref: Mapped[str] = mapped_column(Text, nullable=False)
    expected_resource_version: Mapped[int] = mapped_column(Integer, nullable=False)
    concurrency_policy: Mapped[str] = mapped_column(Text, nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    fencing_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    apply_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="queued", index=True)
    model_output_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
