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


async def new_code(create_invite: CreateInvite) -> str:
    invite = await create_invite(ADMIN)
    assert invite is not None
    return invite.code


async def used_at(engine: AsyncEngine, code: str) -> datetime | None:
    async with engine.connect() as connection:
        return await connection.scalar(select(InviteRow.used_at).where(InviteRow.code == code))


async def test_a_code_works_once(
    engine: AsyncEngine, create_invite: CreateInvite, register: RegisterPlayer
) -> None:
    code = await new_code(create_invite)
    assert (await register(account(990010), "A", code)).outcome is RegistrationOutcome.REGISTERED
    assert await used_at(engine, code) == NOW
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
    assert [await used_at(engine, code) is not None for code in codes].count(True) == 1
