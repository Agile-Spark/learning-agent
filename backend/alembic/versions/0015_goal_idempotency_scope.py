"""Add explicit operation and normalized client-key fields to idempotency rows."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_goal_idempotency_scope"
down_revision: str | None = "0014_mvp56_goal_profile"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "idempotency_record",
        sa.Column("operation", sa.Text(), nullable=False, server_default="legacy"),
    )
    op.add_column(
        "idempotency_record",
        sa.Column("normalized_client_key", sa.Text(), nullable=False, server_default=""),
    )
    op.execute(
        sa.text(
            "UPDATE idempotency_record SET normalized_client_key = btrim(key), "
            "operation = CASE WHEN route = 'POST /goals' THEN 'goals.create' "
            "ELSE route END WHERE normalized_client_key = ''"
        )
    )
    op.create_index(
        "uq_idempotency_owner_operation_client_key",
        "idempotency_record",
        ["owner_user_id", "operation", "normalized_client_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_idempotency_owner_operation_client_key", table_name="idempotency_record")
    op.drop_column("idempotency_record", "normalized_client_key")
    op.drop_column("idempotency_record", "operation")
