"""The dev clock and Procrastinate's job queue schema.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-20

Upgrading Procrastinate: if a new version changes its schema, add a migration that
runs that version's SQL migration files (shipped in procrastinate/sql/migrations).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from procrastinate.schema import SchemaManager

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Drops every object Procrastinate's schema.sql creates; it ships no uninstall script.
DROP_PROCRASTINATE = """
DO $$
DECLARE r record;
BEGIN
    FOR r IN SELECT tablename FROM pg_tables
             WHERE schemaname = current_schema() AND tablename LIKE 'procrastinate%' LOOP
        EXECUTE format('DROP TABLE IF EXISTS %I CASCADE', r.tablename);
    END LOOP;
    FOR r IN SELECT p.oid::regprocedure AS fn FROM pg_proc p
             JOIN pg_namespace n ON n.oid = p.pronamespace
             WHERE n.nspname = current_schema() AND p.proname LIKE 'procrastinate%' LOOP
        EXECUTE format('DROP FUNCTION IF EXISTS %s CASCADE', r.fn);
    END LOOP;
    FOR r IN SELECT t.typname FROM pg_type t
             JOIN pg_namespace n ON n.oid = t.typnamespace
             WHERE n.nspname = current_schema() AND t.typname LIKE 'procrastinate%'
               AND t.typtype IN ('e', 'c') LOOP
        EXECUTE format('DROP TYPE IF EXISTS %I CASCADE', r.typname);
    END LOOP;
END $$;
"""


def execute_raw(sql: str) -> None:
    """Run SQL with no parameters at all, so psycopg leaves `%` and `:` alone.

    `exec_driver_sql` still passes an empty parameter set, which makes psycopg parse
    `%` in Procrastinate's schema (e.g. `format('%I')`) as placeholders.
    """
    dbapi_connection = op.get_bind().connection.dbapi_connection
    if dbapi_connection is None:
        raise RuntimeError("migration has no live DB-API connection")
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute(sql)
    finally:
        cursor.close()


def upgrade() -> None:
    op.create_table(
        "dev_clock",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("offset_seconds", sa.BigInteger(), server_default="0", nullable=False),
        sa.CheckConstraint("id = 1", name=op.f("ck_dev_clock_single_row")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dev_clock")),
    )
    op.execute("INSERT INTO dev_clock (id, offset_seconds) VALUES (1, 0)")
    execute_raw(SchemaManager.get_schema())


def downgrade() -> None:
    execute_raw(DROP_PROCRASTINATE)
    op.drop_table("dev_clock")
