"""RELEASE-1.0 dependency_job PG tables (IMP-9a).

Revision ID: 0006_release10_dependency_job
Revises: 0005_release10_classroom_v2

Adds ``curriculum_resource``／``dependency_job`` for OPS-C1 CAS persistence.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_release10_dependency_job"
down_revision: str | None = "0005_release10_classroom_v2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "curriculum_resource",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("plan_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("content_ref", sa.Text(), nullable=True),
        sa.Column("active_job_id", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_curriculum_resource_owner_user_id", "curriculum_resource", ["owner_user_id"]
    )

    op.create_table(
        "dependency_job",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("task_type", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("resource_id", sa.Text(), nullable=False),
        sa.Column("input_snapshot_ref", sa.Text(), nullable=False),
        sa.Column("expected_resource_version", sa.Integer(), nullable=False),
        sa.Column("concurrency_policy", sa.Text(), nullable=False),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="120"),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("fencing_token", sa.Text(), nullable=True),
        sa.Column("payload_ref", sa.Text(), nullable=True),
        sa.Column("apply_status", sa.Text(), nullable=True),
        sa.Column("failure_code", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="queued"),
        sa.Column("model_output_ref", sa.Text(), nullable=True),
        sa.Column("request_hash", sa.Text(), nullable=True),
        sa.Column("input_payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "owner_user_id",
            "idempotency_key",
            name="uq_dependency_job_owner_idempotency",
        ),
    )
    op.create_index("ix_dependency_job_task_type", "dependency_job", ["task_type"])
    op.create_index("ix_dependency_job_owner_user_id", "dependency_job", ["owner_user_id"])
    op.create_index("ix_dependency_job_resource_id", "dependency_job", ["resource_id"])
    op.create_index("ix_dependency_job_status", "dependency_job", ["status"])


def downgrade() -> None:
    op.drop_index("ix_dependency_job_status", table_name="dependency_job")
    op.drop_index("ix_dependency_job_resource_id", table_name="dependency_job")
    op.drop_index("ix_dependency_job_owner_user_id", table_name="dependency_job")
    op.drop_index("ix_dependency_job_task_type", table_name="dependency_job")
    op.drop_table("dependency_job")
    op.drop_index(
        "ix_curriculum_resource_owner_user_id", table_name="curriculum_resource"
    )
    op.drop_table("curriculum_resource")
