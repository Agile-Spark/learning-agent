"""Persist account authorization version for approval binding.

Revision ID: 0009_release10_authorization_version
Revises: 0008_release10_classroom_approvals
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_release10_auth_version"
down_revision: str | None = "0008_release10_approvals"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user_account",
        sa.Column(
            "authorization_version",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )


def downgrade() -> None:
    op.drop_column("user_account", "authorization_version")
