"""Persist one-time classroom action dispatch and result receipt state."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_release10_action_dispatch"
down_revision: str | None = "0009_release10_auth_version"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("agent_action", sa.Column("execution_token", sa.Text(), nullable=True))
    op.add_column(
        "agent_action",
        sa.Column("execution_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "agent_action", sa.Column("result_idempotency_key", sa.Text(), nullable=True)
    )
    op.add_column("agent_action", sa.Column("result_status", sa.Text(), nullable=True))
    op.add_column(
        "agent_action",
        sa.Column("result_payload", sa.JSON(), nullable=False, server_default="{}"),
    )
    op.add_column(
        "agent_action",
        sa.Column("result_received_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("agent_action", "result_received_at")
    op.drop_column("agent_action", "result_payload")
    op.drop_column("agent_action", "result_status")
    op.drop_column("agent_action", "result_idempotency_key")
    op.drop_column("agent_action", "execution_expires_at")
    op.drop_column("agent_action", "execution_token")
