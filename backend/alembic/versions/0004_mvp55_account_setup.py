"""MVP-5.5 account setup columns.

Revision ID: 0004_mvp55_account_setup
Revises: 0003_mvp54_durable_record

Upgrade marks every existing ``user_account`` row as setup-complete so accounts
that predate this release are not sent through new-user setup.

Downgrade refuses to drop incomplete accounts that already have a learner
profile or a learning goal. Incomplete accounts with neither are deleted, then
``password_hash`` is set NOT NULL again.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_mvp55_account_setup"
down_revision: str | None = "0003_mvp54_durable_record"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user_account",
        sa.Column("tech_directions", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column(
        "user_account",
        sa.Column("setup_completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.alter_column("user_account", "password_hash", existing_type=sa.Text(), nullable=True)
    op.execute(
        sa.text(
            "UPDATE user_account SET setup_completed_at = now() "
            "WHERE setup_completed_at IS NULL"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id FROM user_account WHERE password_hash IS NULL")
    ).fetchall()
    for (user_id,) in rows:
        profile = bind.execute(
            sa.text(
                "SELECT 1 FROM learner_profile WHERE user_id = :user_id "
                "AND (role IS NOT NULL OR profile_version > 0)"
            ),
            {"user_id": user_id},
        ).first()
        goal = bind.execute(
            sa.text("SELECT 1 FROM learning_goal WHERE owner_user_id = :user_id"),
            {"user_id": user_id},
        ).first()
        if profile is not None or goal is not None:
            raise RuntimeError(
                "cannot downgrade 0004: incomplete account has learning data: "
                f"{user_id}"
            )
        bind.execute(
            sa.text("DELETE FROM user_account WHERE id = :user_id"),
            {"user_id": user_id},
        )
    op.alter_column("user_account", "password_hash", existing_type=sa.Text(), nullable=False)
    op.drop_column("user_account", "setup_completed_at")
    op.drop_column("user_account", "tech_directions")
