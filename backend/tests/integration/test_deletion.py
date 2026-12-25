"""/delete and reapply-deletions against real Postgres."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from rankrise import bootstrap, cli
from rankrise.identity.adapters.orm import IdentityRow, UserRow
from rankrise.identity.api import (
    DeletionOutcome,
    PlatformAccount,
    Provider,
    build_delete_player,
    build_reapply_deletions,
    build_register_player,
    forget_old_tombstones,
    load_tombstones,
)
from rankrise.identity.domain.deletion import IdentityHasher
from rankrise.platform import db
from rankrise.platform.clock import FakeClock
from rankrise.platform.config import Settings, get_settings
from rankrise.platform.db import Base
from rankrise.platform.jobs import libpq_conninfo

SALT = "integration-test-salt"
NOW = datetime(2026, 12, 24, tzinfo=UTC)

Sessions = async_sessionmaker[AsyncSession]


def account(external_id: int, provider: Provider = Provider.TELEGRAM) -> PlatformAccount:
    return PlatformAccount(provider, str(external_id))


@pytest.fixture
def sessions(engine: AsyncEngine) -> Sessions:
    return db.create_session_factory(engine)


async def register(sessions: Sessions, player: PlatformAccount, at: datetime = NOW) -> int:
    result = await build_register_player(sessions, FakeClock(at), "UTC", frozenset({player}))(
        player, "Test"
    )
    assert result.player is not None
    return result.player.user_id


async def registered(sessions: Sessions, *user_ids: int) -> set[int]:
    async with sessions() as session:
        return set(await session.scalars(select(UserRow.id).where(UserRow.id.in_(user_ids))))


async def delete(sessions: Sessions, player: PlatformAccount, at: datetime = NOW) -> None:
    delete_player = build_delete_player(sessions, FakeClock(at), SALT)
    await delete_player(player, confirmed=False)
    assert await delete_player(player, confirmed=True) is DeletionOutcome.DELETED


async def test_delete_erases_one_player_and_leaves_hashes(sessions: Sessions) -> None:
    telegram, discord = account(770001), account(770001, Provider.DISCORD)
    user_id, other_id = (
        await register(sessions, telegram),
        await register(sessions, account(770002)),
    )
    async with sessions() as session, session.begin():
        session.add(
            IdentityRow(user_id=user_id, provider="discord", external_id="770001", created_at=NOW)
        )
    delete_player = build_delete_player(sessions, FakeClock(NOW), SALT)

    assert (await delete_player(telegram, confirmed=False)) is DeletionOutcome.NEEDS_CONFIRMATION
    assert await registered(sessions, user_id) == {user_id}
    assert await delete_player(telegram, confirmed=True) is DeletionOutcome.DELETED

    assert await registered(sessions, user_id, other_id) == {other_id}
    assert await delete_player(discord, confirmed=True) is DeletionOutcome.NOT_REGISTERED
    hashes = {tombstone.identity_hash for tombstone in await load_tombstones(sessions)}
    assert {IdentityHasher(SALT)(telegram), IdentityHasher(SALT)(discord)} <= hashes


async def test_without_a_salt_nothing_is_erased(sessions: Sessions) -> None:
    user_id = await register(sessions, account(770010))
    outcome = await build_delete_player(sessions, FakeClock(NOW), None)(
        account(770010), confirmed=True
    )
    assert outcome is DeletionOutcome.UNAVAILABLE
    assert await registered(sessions, user_id) == {user_id}


async def test_reapply_erases_restored_players_but_not_new_ones(sessions: Sessions) -> None:
    restored, returned, untouched = account(770020), account(770021), account(770022)
    day = timedelta(days=1)
    for player in (restored, returned):
        await register(sessions, player, NOW)
        await delete(sessions, player, NOW + day)
    restored_id = await register(sessions, restored, NOW)  # as an old backup would have it
    returned_id = await register(sessions, returned, NOW + 2 * day)  # invited again later
    untouched_id = await register(sessions, untouched, NOW)

    assert await build_reapply_deletions(sessions, SALT)() == 1
    assert await registered(sessions, restored_id, returned_id, untouched_id) == {
        returned_id,
        untouched_id,
    }

    await delete(sessions, returned, NOW + 3 * day)
    latest = {t.identity_hash: t.deleted_at for t in await load_tombstones(sessions)}
    assert latest[IdentityHasher(SALT)(returned)] == NOW + 3 * day


async def test_tombstones_are_forgotten_after_120_days(sessions: Sessions) -> None:
    long_ago = datetime(2020, 1, 1, tzinfo=UTC)  # older than the other tests' tombstones
    older, newer = account(770040), account(770041)
    for player, deleted_at in ((older, long_ago), (newer, long_ago + timedelta(days=1))):
        await register(sessions, player, long_ago)
        await delete(sessions, player, deleted_at)

    await forget_old_tombstones(sessions, FakeClock(long_ago + timedelta(days=120, seconds=1)))
    hashes = {tombstone.identity_hash for tombstone in await load_tombstones(sessions)}
    assert IdentityHasher(SALT)(older) not in hashes
    assert IdentityHasher(SALT)(newer) in hashes


async def test_the_worker_job_forgets_old_tombstones(
    settings: Settings, sessions: Sessions
) -> None:
    long_ago = datetime(2020, 1, 1, tzinfo=UTC)
    await register(sessions, account(770050), long_ago)
    await delete(sessions, account(770050), long_ago)

    app = bootstrap.job_app(settings)
    async with app.open_async():
        job = app.configure_task("identity:purge_deletion_tombstones")
        job_id = await job.defer_async(timestamp=0)
        await app.run_worker_async(wait=False, install_signal_handlers=False)
        [done] = await app.job_manager.list_jobs_async(id=job_id)

    assert done.status == "succeeded"
    hashes = {tombstone.identity_hash for tombstone in await load_tombstones(sessions)}
    assert IdentityHasher(SALT)(account(770050)) not in hashes


def test_every_table_about_a_player_cascades_from_users(database_url: str) -> None:
    """/delete removes the `users` row; anything that does not cascade would be left behind."""
    # Migrating the test database imported every module that defines tables.
    assert "task_exclusions" in Base.metadata.tables
    keys = [key for table in Base.metadata.tables.values() for key in table.foreign_keys]
    assert keys
    assert [key for key in keys if key.ondelete != "CASCADE"] == []


@pytest.fixture
def replaced_database(settings: Settings) -> Iterator[str]:
    """A second database, standing in for the live one a restore replaced."""
    name = "rankrise_old"
    with psycopg.connect(libpq_conninfo(settings.database_url), autocommit=True) as connection:
        connection.execute(f"CREATE DATABASE {name}")
        url = make_url(settings.database_url).set(database=name)
        bootstrap.run_migrations(
            Settings(_env_file=None, database_url=url.render_as_string(hide_password=False))
        )
        yield name
        connection.execute(f"DROP DATABASE {name}")


def test_command_copies_newer_deletions_from_the_replaced_database(
    settings: Settings, replaced_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sync on purpose: the command runs its own event loop, as it does from a shell."""
    monkeypatch.setenv("DELETION_HASH_SALT", SALT)
    get_settings.cache_clear()
    player = account(770030)

    async def in_database(name: str | None, *, erase: bool) -> int:
        url = make_url(settings.database_url)
        url = url.set(database=name) if name is not None else url
        engine = db.create_engine(url.render_as_string(hide_password=False))
        try:
            sessions = db.create_session_factory(engine)
            user_id = await register(sessions, player)
            if erase:
                await delete(sessions, player)
            return user_id
        finally:
            await engine.dispose()

    async def still_there(user_id: int) -> bool:
        engine = db.create_engine(settings.database_url)
        try:
            return bool(await registered(db.create_session_factory(engine), user_id))
        finally:
            await engine.dispose()

    asyncio.run(in_database(replaced_database, erase=True))
    user_id = asyncio.run(in_database(None, erase=False))

    assert cli.run(["reapply-deletions"]) == 0
    assert asyncio.run(still_there(user_id))
    assert cli.run(["reapply-deletions", "--newer-database", replaced_database]) == 0
    assert not asyncio.run(still_there(user_id))
