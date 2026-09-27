"""Persist target-scoped learner profiles and provenance materials."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_mvp56_goal_profile"
down_revision: str | None = "0013_mvp56_goal_deletion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "goal_profile",
        sa.Column("user_id", sa.Text(), primary_key=True),
        sa.Column("goal_id", sa.Text(), primary_key=True),
        sa.Column("profile_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "source_user_profile_version", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("source_material_cursor", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
        sa.Column("payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("user_id", "goal_id", name="uq_goal_profile_user_goal"),
    )
    op.create_index("ix_goal_profile_goal_id", "goal_profile", ["goal_id"])
    op.create_table(
        "goal_profile_material",
        sa.Column("goal_id", sa.Text(), primary_key=True),
        sa.Column("material_id", sa.Text(), primary_key=True),
        sa.Column("material_version", sa.Integer(), primary_key=True),
        sa.Column("source_type", sa.Text(), nullable=False),
        sa.Column("source_ref", sa.Text(), nullable=False),
        sa.Column("summary_hash", sa.Text(), nullable=False),
        sa.Column("visibility", sa.Text(), nullable=False, server_default="goal"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "goal_id", "material_id", "material_version", name="uq_goal_profile_material"
        ),
    )
    op.create_index(
        "ix_goal_profile_material_goal_id", "goal_profile_material", ["goal_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_goal_profile_material_goal_id", table_name="goal_profile_material")
    op.drop_table("goal_profile_material")
    op.drop_index("ix_goal_profile_goal_id", table_name="goal_profile")
    op.drop_table("goal_profile")
