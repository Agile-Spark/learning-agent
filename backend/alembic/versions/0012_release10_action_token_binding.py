"""Persist Sandbox execution audience and nonce binding."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_release10_token_binding"
down_revision: str | None = "0011_release10_outbox_lease"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "agent_action",
        sa.Column(
            "execution_audience",
            sa.Text(),
            nullable=False,
            server_default="sandbox-worker",
        ),
    )
    op.add_column("agent_action", sa.Column("execution_nonce", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("agent_action", "execution_nonce")
    op.drop_column("agent_action", "execution_audience")
