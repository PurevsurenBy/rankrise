"""Invites for more than one player.

Revision ID: 0017
Revises: 0016
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("invites", sa.Column("max_players", sa.Integer(), nullable=True))
    op.add_column("invites", sa.Column("players", sa.Integer(), nullable=True))
    # Every invite so far was for one player.
    op.execute(
        "UPDATE invites SET max_players = 1, players = CASE WHEN used_at IS NULL THEN 0 ELSE 1 END"
    )
    op.alter_column("invites", "max_players", nullable=False)
    op.alter_column("invites", "players", nullable=False)
    op.drop_column("invites", "used_at")


def downgrade() -> None:
    op.add_column("invites", sa.Column("used_at", sa.DateTime(timezone=True), nullable=True))
    # The time of use is gone. A group invite counts as used: it must not admit one more.
    op.execute("UPDATE invites SET used_at = created_at WHERE players > 0 OR max_players > 1")
    op.drop_column("invites", "players")
    op.drop_column("invites", "max_players")
