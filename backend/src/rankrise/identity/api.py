"""Public interface of the identity context."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.identity.adapters.repository import SqlPlayerRepository
from rankrise.identity.application.register import (
    RegisterPlayer,
    RegistrationOutcome,
    RegistrationResult,
)
from rankrise.identity.domain.model import AccessPolicy, PlatformAccount, Player, Provider
from rankrise.platform.clock import Clock

__all__ = [
    "PlatformAccount",
    "Player",
    "Provider",
    "RegistrationOutcome",
    "RegistrationResult",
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
