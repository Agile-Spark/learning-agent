"""Scope idempotency primary key by operation."""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0016_idem_pk"
down_revision: str | None = "0015_goal_idempotency_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("pk_idempotency_record", "idempotency_record", type_="primary")
    op.create_primary_key(
        "pk_idempotency_record",
        "idempotency_record",
        ["owner_user_id", "operation", "key"],
    )


def downgrade() -> None:
    op.drop_constraint("pk_idempotency_record", "idempotency_record", type_="primary")
    op.create_primary_key(
        "pk_idempotency_record",
        "idempotency_record",
        ["owner_user_id", "key"],
    )
