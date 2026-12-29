"""Let the game rules alone decide how many tasks a player can exclude.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-29
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_task_exclusions_at_most_four"), "task_exclusions", type_="check")


def downgrade() -> None:
    # NOT VALID: players may already have excluded more, and those rows stay as they are.
    op.execute(
        "ALTER TABLE task_exclusions ADD CONSTRAINT ck_task_exclusions_at_most_four "
        "CHECK (cardinality(task_keys) <= 4) NOT VALID"
    )
