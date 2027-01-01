"""Invite codes against real Postgres, including two /start messages racing."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise.identity.adapters.orm import InviteRow
from rankrise.identity.api import (
    PlatformAccount,
    Provider,
    RegistrationOutcome,
    build_create_invite,
    build_register_player,
)
from rankrise.identity.application.invite import CreateInvite
from rankrise.identity.application.register import RegisterPlayer
from rankrise.platform import db
from rankrise.platform.clock import FakeClock

NOW = datetime(2026, 12, 24, tzinfo=UTC)
ADMIN = PlatformAccount(Provider.TELEGRAM, "990001")


def account(external_id: int) -> PlatformAccount:
    return PlatformAccount(Provider.TELEGRAM, str(external_id))


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(NOW)


@pytest.fixture
def create_invite(engine: AsyncEngine, clock: FakeClock) -> CreateInvite:
    return build_create_invite(db.create_session_factory(engine), clock, frozenset({ADMIN}))


@pytest.fixture
def register(engine: AsyncEngine, clock: FakeClock) -> RegisterPlayer:
    return build_register_player(
        db.create_session_factory(engine), clock, "UTC", frozenset({ADMIN})
    )


async def new_code(create_invite: CreateInvite, *, group: bool = False) -> str:
    invite = await create_invite(ADMIN, group=group)
    assert invite is not None
    return invite.code


async def players(engine: AsyncEngine, code: str) -> int | None:
    async with engine.connect() as connection:
        return await connection.scalar(select(InviteRow.players).where(InviteRow.code == code))


async def test_a_code_works_once(
    engine: AsyncEngine, create_invite: CreateInvite, register: RegisterPlayer
) -> None:
    code = await new_code(create_invite)
    assert (await register(account(990010), "A", code)).outcome is RegistrationOutcome.REGISTERED
    assert await players(engine, code) == 1
    assert (
        await register(account(990011), "B", code)
    ).outcome is RegistrationOutcome.INVALID_INVITE


async def test_an_expired_or_unknown_code_is_refused(
    create_invite: CreateInvite, register: RegisterPlayer, clock: FakeClock
) -> None:
    code = await new_code(create_invite)
    clock.advance(timedelta(days=7))
    for bad in (code, "no-such-code"):
        result = await register(account(990020), "C", bad)
        assert result.outcome is RegistrationOutcome.INVALID_INVITE


async def test_two_people_racing_for_one_code(
    create_invite: CreateInvite, register: RegisterPlayer
) -> None:
    code = await new_code(create_invite)
    results = await asyncio.gather(
        *(register(account(990030 + n), "Racer", code) for n in range(5))
    )
    assert [r.player is not None for r in results].count(True) == 1


async def test_one_person_racing_keeps_one_player_and_one_used_code(
    engine: AsyncEngine, create_invite: CreateInvite, register: RegisterPlayer
) -> None:
    codes = [await new_code(create_invite) for _ in range(2)]
    results = await asyncio.gather(
        *(register(account(990040), "D", code) for code in [*codes, codes[0]])
    )
    assert len({r.player for r in results}) == 1
    assert results[0].player is not None
    assert sorted([await players(engine, code) or 0 for code in codes]) == [0, 1]


async def test_a_group_code_admits_the_first_thirty(
    engine: AsyncEngine, create_invite: CreateInvite, register: RegisterPlayer, clock: FakeClock
) -> None:
    code = await new_code(create_invite, group=True)
    first = await register(account(990100), "First", code)
    assert first.outcome is RegistrationOutcome.REGISTERED
    # Opening the link again takes no second place.
    again = await register(account(990100), "First", code)
    assert again.outcome is RegistrationOutcome.RETURNING
    assert await players(engine, code) == 1

    clock.advance(timedelta(days=89))
    rush = await asyncio.gather(*(register(account(990101 + n), "Racer", code) for n in range(35)))
    assert [result.player is not None for result in rush].count(True) == 29
    assert await players(engine, code) == 30


async def test_a_new_group_code_closes_only_the_one_before(
    create_invite: CreateInvite, register: RegisterPlayer, clock: FakeClock
) -> None:
    personal = await new_code(create_invite)
    old, new = [await new_code(create_invite, group=True) for _ in range(2)]
    closed = await register(account(990200), "E", old)
    assert closed.outcome is RegistrationOutcome.INVALID_INVITE
    for n, code in enumerate((personal, new)):
        result = await register(account(990201 + n), "F", code)
        assert result.outcome is RegistrationOutcome.REGISTERED
    clock.advance(timedelta(days=90))
    expired = await register(account(990210), "G", new)
    assert expired.outcome is RegistrationOutcome.INVALID_INVITE
