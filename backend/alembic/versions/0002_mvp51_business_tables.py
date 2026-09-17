"""MVP-5.1 min persistence tables beyond user_account.

Revision ID: 0002_mvp51_business_tables
Revises: 0001_mvp51_min_persistence
Create Date: 2026-09-17
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_mvp51_business_tables"
down_revision: str | None = "0001_mvp51_min_persistence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "learner_profile",
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=True),
        sa.Column("custom_label", sa.Text(), nullable=True),
        sa.Column("tech_basics", sa.JSON(), nullable=False),
        sa.Column("preferences", sa.JSON(), nullable=False),
        sa.Column("socratic_dial_base", sa.Text(), nullable=True),
        sa.Column("profile_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("profile_json", sa.JSON(), nullable=False),
        sa.Column("chat_turns", sa.JSON(), nullable=False),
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
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_learner_profile")),
    )

    op.create_table(
        "learning_goal",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("course_version_id", sa.Text(), nullable=True),
        sa.Column("parsed_fields", sa.JSON(), nullable=False),
        sa.Column("plan_json", sa.JSON(), nullable=True),
        sa.Column("diagnostic_json", sa.JSON(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_learning_goal")),
    )
    op.create_index(
        op.f("ix_learning_goal_owner_user_id"),
        "learning_goal",
        ["owner_user_id"],
        unique=False,
    )

    op.create_table(
        "classroom_thread",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("goal_id", sa.Text(), nullable=False),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("course_version_id", sa.Text(), nullable=False),
        sa.Column("phase", sa.Text(), nullable=False),
        sa.Column("current_node_id", sa.Text(), nullable=False),
        sa.Column("checkpoint_ref", sa.Text(), nullable=True),
        sa.Column("intensity", sa.Text(), nullable=False, server_default="hint"),
        sa.Column("dial", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("script_level", sa.Text(), nullable=False, server_default="L0"),
        sa.Column(
            "same_level_attempt_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "help_pending_retest",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("schema_version", sa.Integer(), nullable=False, server_default="1"),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_classroom_thread")),
        sa.UniqueConstraint("goal_id", name=op.f("uq_classroom_thread_goal_id")),
    )
    op.create_index(
        op.f("ix_classroom_thread_goal_id"),
        "classroom_thread",
        ["goal_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_classroom_thread_owner_user_id"),
        "classroom_thread",
        ["owner_user_id"],
        unique=False,
    )

    op.create_table(
        "learning_event",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("thread_id", sa.Text(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_learning_event")),
        sa.UniqueConstraint(
            "thread_id",
            "seq",
            name="uq_learning_event_thread_seq",
        ),
    )
    op.create_index(
        op.f("ix_learning_event_thread_id"),
        "learning_event",
        ["thread_id"],
        unique=False,
    )

    op.create_table(
        "idempotency_record",
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("request_hash", sa.Text(), nullable=False),
        sa.Column("route", sa.Text(), nullable=False),
        sa.Column("resource_id", sa.Text(), nullable=True),
        sa.Column("response_status", sa.Integer(), nullable=False),
        sa.Column("response_body", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "owner_user_id",
            "key",
            name=op.f("pk_idempotency_record"),
        ),
    )

    op.create_table(
        "classroom_checkpoint",
        sa.Column("checkpoint_id", sa.Text(), nullable=False),
        sa.Column("thread_id", sa.Text(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("graph_state", sa.JSON(), nullable=False),
        sa.Column("parent_checkpoint_id", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("checkpoint_id", name=op.f("pk_classroom_checkpoint")),
    )
    op.create_index(
        op.f("ix_classroom_checkpoint_thread_id"),
        "classroom_checkpoint",
        ["thread_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_classroom_checkpoint_thread_id"),
        table_name="classroom_checkpoint",
    )
    op.drop_table("classroom_checkpoint")
    op.drop_table("idempotency_record")
    op.drop_index(op.f("ix_learning_event_thread_id"), table_name="learning_event")
    op.drop_table("learning_event")
    op.drop_index(
        op.f("ix_classroom_thread_owner_user_id"),
        table_name="classroom_thread",
    )
    op.drop_index(op.f("ix_classroom_thread_goal_id"), table_name="classroom_thread")
    op.drop_table("classroom_thread")
    op.drop_index(op.f("ix_learning_goal_owner_user_id"), table_name="learning_goal")
    op.drop_table("learning_goal")
    op.drop_table("learner_profile")
