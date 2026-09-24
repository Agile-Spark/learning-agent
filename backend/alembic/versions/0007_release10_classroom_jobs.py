"""Durable Classroom Run jobs and notification outbox.

Revision ID: 0007_release10_classroom_jobs
Revises: 0006_release10_dependency_job
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_release10_classroom_jobs"
down_revision: str | None = "0006_release10_dependency_job"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "classroom_run_job",
        sa.Column("run_id", sa.Text(), primary_key=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("worker_id", sa.Text(), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fencing_token", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("attempt_no", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "side_effect_dispatched", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_classroom_run_job_status", "classroom_run_job", ["status"])
    op.create_table(
        "classroom_outbox",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("run_id", sa.Text(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_classroom_outbox_run_id", "classroom_outbox", ["run_id"])

    op.execute(
        "INSERT INTO classroom_run_job (run_id, status, attempt_no, fencing_token) "
        "SELECT id, 'queued', active_attempt, 0 FROM agent_run WHERE status = 'queued'"
    )


def downgrade() -> None:
    op.drop_index("ix_classroom_outbox_run_id", table_name="classroom_outbox")
    op.drop_table("classroom_outbox")
    op.drop_index("ix_classroom_run_job_status", table_name="classroom_run_job")
    op.drop_table("classroom_run_job")
