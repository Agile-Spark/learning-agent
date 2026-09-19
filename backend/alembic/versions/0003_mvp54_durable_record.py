"""MVP-5.4 durable records after 0002.

Revision ID: 0003_mvp54_durable_record
Revises: 0002_mvp51_business_tables
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_mvp54_durable_record"
down_revision: str | None = "0002_mvp51_business_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "durable_record",
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("doc_id", sa.Text(), nullable=False),
        sa.Column("owner_user_id", sa.Text(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("kind", "doc_id"),
    )
    op.create_index(
        "ix_durable_record_owner_user_id",
        "durable_record",
        ["owner_user_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_durable_record_owner_user_id", table_name="durable_record")
    op.drop_table("durable_record")
