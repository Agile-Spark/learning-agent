"""Persist MVP-5.6 goal lifecycle and deletion tombstones."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_mvp56_goal_deletion"
down_revision: str | None = "0012_release10_token_binding"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "learning_goal",
        sa.Column("lifecycle_status", sa.Text(), nullable=False, server_default="active"),
    )
    op.add_column(
        "learning_goal",
        sa.Column("fencing_version", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("learning_goal", sa.Column("deletion_request_id", sa.Text(), nullable=True))
    op.create_index(
        "ix_learning_goal_deletion_request_id", "learning_goal", ["deletion_request_id"]
    )
    op.create_table(
        "goal_deletion_request",
        sa.Column("request_id", sa.Text(), primary_key=True),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("goal_id", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="processing"),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("owner_user_id", "idempotency_key", name="uq_goal_deletion_owner_key"),
    )
    op.create_index(
        "ix_goal_deletion_request_owner_user_id", "goal_deletion_request", ["owner_user_id"]
    )
    op.create_index("ix_goal_deletion_request_goal_id", "goal_deletion_request", ["goal_id"])


def downgrade() -> None:
    op.drop_index("ix_goal_deletion_request_goal_id", table_name="goal_deletion_request")
    op.drop_index("ix_goal_deletion_request_owner_user_id", table_name="goal_deletion_request")
    op.drop_table("goal_deletion_request")
    op.drop_index("ix_learning_goal_deletion_request_id", table_name="learning_goal")
    op.drop_column("learning_goal", "deletion_request_id")
    op.drop_column("learning_goal", "fencing_version")
    op.drop_column("learning_goal", "lifecycle_status")
