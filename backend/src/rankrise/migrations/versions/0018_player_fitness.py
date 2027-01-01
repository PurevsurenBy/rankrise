"""How fit each player says they are.

Revision ID: 0018
Revises: 0017
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "player_fitness",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("strength", sa.String(length=16), nullable=False),
        sa.Column("endurance", sa.String(length=16), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_player_fitness_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_player_fitness")),
    )


def downgrade() -> None:
    op.drop_table("player_fitness")
