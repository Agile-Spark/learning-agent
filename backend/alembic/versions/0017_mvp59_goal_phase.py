"""Add the public goal phase without removing legacy status."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_mvp59_goal_phase"
down_revision: str | None = "0016_idem_pk"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "learning_goal",
        sa.Column(
            "goal_phase",
            sa.Text(),
            nullable=False,
            server_default="pending_confirmation",
        ),
    )
    op.add_column(
        "learning_goal", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("learning_goal", sa.Column("quota_policy", sa.JSON(), nullable=True))
    op.add_column(
        "learning_goal",
        sa.Column("migration_status", sa.Text(), nullable=False, server_default="review_required"),
    )
    op.add_column("learning_goal", sa.Column("current_draft_version", sa.Integer(), nullable=True))
    op.add_column("learning_goal", sa.Column("confirmed_version", sa.Integer(), nullable=True))
    op.add_column(
        "learning_goal",
        sa.Column("classroom_started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("learning_goal", sa.Column("classroom_thread_id", sa.Text(), nullable=True))
    op.create_table(
        "goal_syllabus_version",
        sa.Column("goal_id", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("source_run_id", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("goal_id", "version"),
    )
    op.create_index("ix_goal_syllabus_version_owner", "goal_syllabus_version", ["owner_user_id"])
    op.create_table(
        "goal_syllabus_node",
        sa.Column("goal_id", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("node_id", sa.Text(), nullable=False),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("node_order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["goal_id", "version"],
            ["goal_syllabus_version.goal_id", "goal_syllabus_version.version"],
        ),
        sa.PrimaryKeyConstraint("goal_id", "version", "node_id"),
        sa.UniqueConstraint("goal_id", "version", "node_order", name="uq_goal_syllabus_node_order"),
    )
    op.create_index("ix_goal_syllabus_node_owner", "goal_syllabus_node", ["owner_user_id"])
    op.create_table(
        "goal_conversation_state",
        sa.Column("goal_id", sa.Text(), nullable=False),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("composer", sa.Text(), nullable=False, server_default=""),
        sa.Column("composer_revision", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("clarification_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("adjustment_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("topic_completion_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("topic_assessment", sa.Text(), nullable=False, server_default="unknown"),
        sa.Column("topic_name", sa.Text(), nullable=True),
        sa.Column("topic_source_snippet", sa.Text(), nullable=True),
        sa.Column("topic_source_turn_id", sa.Text(), nullable=True),
        sa.Column("topic_extractor_version", sa.Text(), nullable=True),
        sa.Column("current_question", sa.Text(), nullable=True),
        sa.Column("agent_phase", sa.Text(), nullable=False, server_default="opening"),
        sa.Column("in_flight_run_id", sa.Text(), nullable=True),
        sa.Column("last_error_code", sa.Text(), nullable=True),
        sa.Column("last_failed_generation_request_id", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("goal_id"),
    )
    op.create_index(
        "ix_goal_conversation_state_owner", "goal_conversation_state", ["owner_user_id"]
    )
    op.create_table(
        "goal_conversation_turn",
        sa.Column("turn_id", sa.Text(), nullable=False),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("goal_id", sa.Text(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.Text(), nullable=False),
        sa.Column("route", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("request_hash", sa.Text(), nullable=True),
        sa.Column("retry_of_request_id", sa.Text(), nullable=True),
        sa.Column("run_id", sa.Text(), nullable=True),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("quota_kind", sa.Text(), nullable=True),
        sa.Column("accepted_clarification_count", sa.Integer(), nullable=True),
        sa.Column("accepted_adjustment_count", sa.Integer(), nullable=True),
        sa.Column("accepted_topic_completion_count", sa.Integer(), nullable=True),
        sa.Column("topic_name", sa.Text(), nullable=True),
        sa.Column("topic_source_snippet", sa.Text(), nullable=True),
        sa.Column("topic_extractor_version", sa.Text(), nullable=True),
        sa.Column(
            "accepted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("result_status", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("turn_id"),
        sa.UniqueConstraint("goal_id", "seq", name="uq_goal_conversation_turn_seq"),
        sa.UniqueConstraint(
            "owner_user_id", "route", "idempotency_key", name="uq_goal_conversation_request"
        ),
    )
    op.create_index("ix_goal_conversation_turn_owner", "goal_conversation_turn", ["owner_user_id"])
    op.create_index("ix_goal_conversation_turn_goal", "goal_conversation_turn", ["goal_id"])
    op.create_table(
        "goal_conversation_run",
        sa.Column("run_id", sa.Text(), nullable=False),
        sa.Column("goal_id", sa.Text(), nullable=False),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("turn_id", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("fencing_version", sa.Integer(), nullable=False),
        sa.Column("draft_base_version", sa.Integer(), nullable=True),
        sa.Column("lease_owner", sa.Text(), nullable=True),
        sa.Column("lease_token", sa.Text(), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "accepted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("last_error_code", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("run_id"),
        sa.UniqueConstraint("turn_id", name="uq_goal_conversation_run_turn"),
    )
    op.create_index("ix_goal_conversation_run_goal", "goal_conversation_run", ["goal_id"])
    op.create_index("ix_goal_conversation_run_owner", "goal_conversation_run", ["owner_user_id"])
    op.create_table(
        "goal_migration_issue",
        sa.Column("goal_id", sa.Text(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("disposition", sa.Text(), nullable=False, server_default="open"),
        sa.Column("details", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("goal_id", "code"),
    )
    op.create_index("ix_goal_migration_issue_owner", "goal_migration_issue", ["owner_user_id"])
    op.create_table(
        "goal_migration_checkpoint",
        sa.Column("goal_id", sa.Text(), nullable=False),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("source_hash", sa.Text(), nullable=False),
        sa.Column("calculation_version", sa.Text(), nullable=False),
        sa.Column(
            "checked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("goal_id"),
    )
    op.create_index(
        "ix_goal_migration_checkpoint_owner", "goal_migration_checkpoint", ["owner_user_id"]
    )
    op.execute(sa.text("UPDATE learning_goal SET migration_status = 'review_required'"))
    op.execute(
        sa.text(
            "INSERT INTO goal_migration_issue (goal_id, owner_user_id, code) "
            "SELECT id, owner_user_id, 'HISTORICAL_GOAL_NOT_RECONCILED' FROM learning_goal"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO goal_migration_issue (goal_id, owner_user_id, code) "
            "SELECT id, owner_user_id, 'QUOTA_RECONCILIATION_REQUIRED' "
            "FROM learning_goal WHERE status NOT IN ('active', 'paused', 'completed', 'archived')"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO goal_migration_issue (goal_id, owner_user_id, code) "
            "SELECT id, owner_user_id, 'TOPIC_SOURCE_UNVERIFIED' "
            "FROM learning_goal WHERE status NOT IN ('active', 'paused', 'completed', 'archived')"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO goal_migration_issue (goal_id, owner_user_id, code) "
            "SELECT id, owner_user_id, 'PAUSED_WITHOUT_CLASSROOM_THREAD' "
            "FROM learning_goal WHERE status = 'paused' AND NOT EXISTS ("
            "SELECT 1 FROM classroom_thread WHERE classroom_thread.goal_id = learning_goal.id)"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO goal_migration_issue (goal_id, owner_user_id, code) "
            "SELECT id, owner_user_id, 'LEGACY_COMPLETION_UNVERIFIED' "
            "FROM learning_goal WHERE status IN ('completed', 'archived')"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO goal_migration_issue (goal_id, owner_user_id, code) "
            "SELECT goal_id, MIN(owner_user_id), 'LEGACY_PERMANENT_DELETE_TOMBSTONE' "
            "FROM goal_deletion_request WHERE status = 'deleted' "
            "AND NOT EXISTS (SELECT 1 FROM learning_goal "
            "WHERE learning_goal.id = goal_deletion_request.goal_id) "
            "GROUP BY goal_id"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO goal_migration_issue (goal_id, owner_user_id, code) "
            "SELECT goal_id, MIN(owner_user_id), 'LEGACY_TOMBSTONE_OWNER_CONFLICT' "
            "FROM goal_deletion_request WHERE status = 'deleted' "
            "GROUP BY goal_id HAVING COUNT(DISTINCT owner_user_id) > 1"
        )
    )
    op.execute(
        sa.text(
            "UPDATE learning_goal SET goal_phase = CASE "
            "WHEN status = 'completed' THEN 'completed' "
            "WHEN status = 'archived' THEN 'archived' "
            "WHEN status = 'paused' THEN 'studying' "
            "WHEN status = 'active' AND EXISTS ("
            "SELECT 1 FROM classroom_thread WHERE classroom_thread.goal_id = learning_goal.id"
            ") THEN 'studying' "
            "WHEN status = 'active' THEN 'confirmed' "
            "ELSE 'pending_confirmation' END"
        )
    )
    op.create_index(
        "ix_learning_goal_owner_phase", "learning_goal", ["owner_user_id", "goal_phase"]
    )


def downgrade() -> None:
    op.drop_index("ix_goal_migration_checkpoint_owner", table_name="goal_migration_checkpoint")
    op.drop_table("goal_migration_checkpoint")
    op.drop_index("ix_goal_migration_issue_owner", table_name="goal_migration_issue")
    op.drop_table("goal_migration_issue")
    op.drop_index("ix_goal_conversation_run_owner", table_name="goal_conversation_run")
    op.drop_index("ix_goal_conversation_run_goal", table_name="goal_conversation_run")
    op.drop_table("goal_conversation_run")
    op.drop_index("ix_goal_conversation_turn_goal", table_name="goal_conversation_turn")
    op.drop_index("ix_goal_conversation_turn_owner", table_name="goal_conversation_turn")
    op.drop_table("goal_conversation_turn")
    op.drop_index("ix_goal_conversation_state_owner", table_name="goal_conversation_state")
    op.drop_table("goal_conversation_state")
    op.drop_index("ix_goal_syllabus_node_owner", table_name="goal_syllabus_node")
    op.drop_table("goal_syllabus_node")
    op.drop_index("ix_goal_syllabus_version_owner", table_name="goal_syllabus_version")
    op.drop_table("goal_syllabus_version")
    op.drop_index("ix_learning_goal_owner_phase", table_name="learning_goal")
    op.drop_column("learning_goal", "confirmed_version")
    op.drop_column("learning_goal", "classroom_thread_id")
    op.drop_column("learning_goal", "classroom_started_at")
    op.drop_column("learning_goal", "current_draft_version")
    op.drop_column("learning_goal", "deleted_at")
    op.drop_column("learning_goal", "quota_policy")
    op.drop_column("learning_goal", "migration_status")
    op.drop_column("learning_goal", "goal_phase")
