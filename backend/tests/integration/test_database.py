from datetime import UTC, datetime

from alembic import command
from sqlalchemy import func, inspect, select
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise import bootstrap, cli
from rankrise.identity.adapters.orm import IdentityRow
from rankrise.identity.adapters.repository import SqlPlayerRepository
from rankrise.identity.api import (
    PlatformAccount,
    Provider,
    RegistrationOutcome,
    build_register_player,
)
from rankrise.platform import db
from rankrise.platform.clock import FakeClock
from rankrise.platform.config import Settings

NOW = datetime(2026, 12, 20, tzinfo=UTC)


async def table_names(engine: AsyncEngine) -> set[str]:
    async with engine.connect() as connection:
        return set(await connection.run_sync(lambda sync: inspect(sync).get_table_names()))


async def test_migrate_creates_the_tables(engine: AsyncEngine) -> None:
    tables = await table_names(engine)
    assert {"users", "identities", "dev_clock", "alembic_version"} <= tables
    assert "procrastinate_jobs" in tables


def test_migrations_match_the_models(settings: Settings) -> None:
    """Fails if a model changed without a migration (alembic check)."""
    command.check(bootstrap.migrations_config(settings.database_url))


def test_downgrade_and_upgrade_round_trip(settings: Settings) -> None:
    config = bootstrap.migrations_config(settings.database_url)
    command.downgrade(config, "base")
    command.upgrade(config, "head")


def test_migrate_command_is_idempotent(settings: Settings) -> None:
    assert cli.run(["migrate"]) == 0


def test_healthcheck_passes_against_a_live_database(settings: Settings) -> None:
    assert cli.run(["healthcheck"]) == 0


async def test_registration_is_idempotent_per_identity(engine: AsyncEngine) -> None:
    admin = PlatformAccount(Provider.TELEGRAM, "777001")
    register = build_register_player(
        db.create_session_factory(engine), FakeClock(NOW), "UTC", frozenset({admin})
    )

    first = await register(admin, "Purev")
    again = await register(admin, "Purev")
    stranger = await register(PlatformAccount(Provider.TELEGRAM, "777002"), "Eve")

    assert first.outcome is RegistrationOutcome.REGISTERED
    assert again.outcome is RegistrationOutcome.RETURNING
    assert again.player == first.player
    assert stranger.outcome is RegistrationOutcome.NOT_INVITED


async def test_duplicate_create_returns_the_existing_player(engine: AsyncEngine) -> None:
    """Two /start updates racing: the unique constraint keeps one user per identity."""
    account = PlatformAccount(Provider.TELEGRAM, "777003")
    repository = SqlPlayerRepository(db.create_session_factory(engine))

    first = await repository.create(account, "Purev", "UTC", NOW)
    second = await repository.create(account, "Purev", "UTC", NOW)

    assert second == first
    async with engine.connect() as connection:
        count = await connection.scalar(
            select(func.count()).where(IdentityRow.external_id == account.external_id)
        )
    assert count == 1
