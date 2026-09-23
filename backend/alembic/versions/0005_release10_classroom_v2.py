"""RELEASE-1.0 Classroom v2 tables + thread column extensions.

Revision ID: 0005_release10_classroom_v2
Revises: 0004_mvp55_account_setup

Adds ``agent_run``／``agent_attempt``／``classroom_event_journal`` and
v2 columns on existing ``classroom_thread`` (business_version／active_run_id／
event_head). Existing MVP thread rows remain valid; new columns default safely.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_release10_classroom_v2"
down_revision: str | None = "0004_mvp55_account_setup"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "classroom_thread",
        sa.Column("business_version", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "classroom_thread",
        sa.Column("active_run_id", sa.Text(), nullable=True),
    )
    op.add_column(
        "classroom_thread",
        sa.Column("event_head", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_table(
        "agent_run",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("thread_id", sa.Text(), nullable=False),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("intent", sa.Text(), nullable=False),
        sa.Column("task_semantics", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="queued"),
        sa.Column("outcome", sa.Text(), nullable=True),
        sa.Column("original_task_completed", sa.Boolean(), nullable=True),
        sa.Column("input_snapshot_ref", sa.Text(), nullable=True),
        sa.Column("context_refs", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("fixed_input", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("graph_version", sa.Text(), nullable=True),
        sa.Column("policy_version", sa.Text(), nullable=True),
        sa.Column("prompt_version", sa.Text(), nullable=True),
        sa.Column("tool_version", sa.Text(), nullable=True),
        sa.Column("active_attempt", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("request_hash", sa.Text(), nullable=True),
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
            name="uq_agent_run_owner_idempotency",
        ),
    )
    op.create_index("ix_agent_run_thread_id", "agent_run", ["thread_id"])
    op.create_index("ix_agent_run_owner_user_id", "agent_run", ["owner_user_id"])

    op.create_table(
        "agent_attempt",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("run_id", sa.Text(), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("worker_id", sa.Text(), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fencing_token", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("graph_thread_id", sa.Text(), nullable=True),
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
        sa.UniqueConstraint("run_id", "attempt_no", name="uq_agent_attempt_run_no"),
    )
    op.create_index("ix_agent_attempt_run_id", "agent_attempt", ["run_id"])

    op.create_table(
        "classroom_event_journal",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("thread_id", sa.Text(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("run_id", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "thread_id", "seq", name="uq_classroom_event_journal_thread_seq"
        ),
    )
    op.create_index(
        "ix_classroom_event_journal_thread_id", "classroom_event_journal", ["thread_id"]
    )
    op.create_index(
        "ix_classroom_event_journal_run_id", "classroom_event_journal", ["run_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_classroom_event_journal_run_id", table_name="classroom_event_journal")
    op.drop_index("ix_classroom_event_journal_thread_id", table_name="classroom_event_journal")
    op.drop_table("classroom_event_journal")
    op.drop_index("ix_agent_attempt_run_id", table_name="agent_attempt")
    op.drop_table("agent_attempt")
    op.drop_index("ix_agent_run_owner_user_id", table_name="agent_run")
    op.drop_index("ix_agent_run_thread_id", table_name="agent_run")
    op.drop_table("agent_run")
    op.drop_column("classroom_thread", "event_head")
    op.drop_column("classroom_thread", "active_run_id")
    op.drop_column("classroom_thread", "business_version")
