"""Public interface of the identity context."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.identity.adapters.repository import SqlInviteRepository, SqlPlayerRepository
from rankrise.identity.application.invite import CreateInvite
from rankrise.identity.application.register import (
    RegisterPlayer,
    RegistrationOutcome,
    RegistrationResult,
)
from rankrise.identity.domain.model import (
    AccessPolicy,
    Invite,
    PlatformAccount,
    Player,
    Provider,
)
from rankrise.platform.clock import Clock

__all__ = [
    "Invite",
    "PlatformAccount",
    "Player",
    "Provider",
    "RegistrationOutcome",
    "RegistrationResult",
    "build_create_invite",
    "build_register_player",
]


def build_register_player(
    session_factory: async_sessionmaker[AsyncSession],
    clock: Clock,
    default_timezone: str,
    admins: frozenset[PlatformAccount],
) -> RegisterPlayer:
    return RegisterPlayer(
        SqlPlayerRepository(session_factory), AccessPolicy(admins), clock, default_timezone
    )


def build_create_invite(
    session_factory: async_sessionmaker[AsyncSession],
    clock: Clock,
    admins: frozenset[PlatformAccount],
) -> CreateInvite:
    return CreateInvite(SqlInviteRepository(session_factory), AccessPolicy(admins), clock)
