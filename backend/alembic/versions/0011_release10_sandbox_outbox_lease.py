"""Lease fields for cross-process Sandbox dispatch outbox."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_release10_outbox_lease"
down_revision: str | None = "0010_release10_action_dispatch"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("classroom_outbox", sa.Column("lease_owner", sa.Text(), nullable=True))
    op.add_column(
        "classroom_outbox",
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "classroom_outbox",
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index(
        "ix_classroom_outbox_lease_owner", "classroom_outbox", ["lease_owner"]
    )


def downgrade() -> None:
    op.drop_index("ix_classroom_outbox_lease_owner", table_name="classroom_outbox")
    op.drop_column("classroom_outbox", "attempts")
    op.drop_column("classroom_outbox", "lease_until")
    op.drop_column("classroom_outbox", "lease_owner")
