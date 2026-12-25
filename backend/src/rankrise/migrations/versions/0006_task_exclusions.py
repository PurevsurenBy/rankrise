"""The tasks each player cannot do.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "task_exclusions",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("task_keys", postgresql.ARRAY(sa.String(length=64)), nullable=False),
        sa.CheckConstraint(
            "cardinality(task_keys) <= 4", name=op.f("ck_task_exclusions_at_most_four")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_task_exclusions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_task_exclusions")),
    )


def downgrade() -> None:
    op.drop_table("task_exclusions")
