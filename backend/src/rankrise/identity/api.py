"""Public interface of the identity context."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.identity.adapters.deletion import SqlDeletionRepository
from rankrise.identity.adapters.jobs import build_tombstone_cleanup_blueprint
from rankrise.identity.adapters.repository import SqlInviteRepository, SqlPlayerRepository
from rankrise.identity.application.delete import (
    CONFIRMATION_WINDOW,
    DeletePlayer,
    DeletionOutcome,
    ReapplyDeletions,
)
from rankrise.identity.application.invite import (
    GROUP_INVITE_LIFETIME,
    GROUP_INVITE_PLAYERS,
    INVITE_LIFETIME,
    CreateInvite,
)
from rankrise.identity.application.register import (
    RegisterPlayer,
    RegistrationOutcome,
    RegistrationResult,
)
from rankrise.identity.application.settings import PlayerSettings
from rankrise.identity.domain.deletion import IdentityHasher, Tombstone
from rankrise.identity.domain.model import (
    AccessPolicy,
    Invite,
    PlatformAccount,
    Player,
    Provider,
)
from rankrise.platform.clock import Clock

__all__ = [
    "CONFIRMATION_WINDOW",
    "GROUP_INVITE_LIFETIME",
    "GROUP_INVITE_PLAYERS",
    "INVITE_LIFETIME",
    "DeletionOutcome",
    "Invite",
    "PlatformAccount",
    "Player",
    "Provider",
    "RegistrationOutcome",
    "RegistrationResult",
    "Tombstone",
    "build_create_invite",
    "build_delete_player",
    "build_player_settings",
    "build_reapply_deletions",
    "build_register_player",
    "build_tombstone_cleanup_blueprint",
    "forget_old_tombstones",
    "load_accounts",
    "load_players_with_timezone",
    "load_tombstones",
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


def build_delete_player(
    session_factory: async_sessionmaker[AsyncSession], clock: Clock, salt: str | None
) -> DeletePlayer:
    hasher = IdentityHasher(salt) if salt is not None else None
    return DeletePlayer(SqlDeletionRepository(session_factory), clock, hasher)


def build_reapply_deletions(
    session_factory: async_sessionmaker[AsyncSession], salt: str
) -> ReapplyDeletions:
    return ReapplyDeletions(SqlDeletionRepository(session_factory), IdentityHasher(salt))


async def load_tombstones(session_factory: async_sessionmaker[AsyncSession]) -> list[Tombstone]:
    return await SqlDeletionRepository(session_factory).tombstones()


async def forget_old_tombstones(
    session_factory: async_sessionmaker[AsyncSession], clock: Clock
) -> None:
    await SqlDeletionRepository(session_factory).forget_old_tombstones(clock.now())


def build_player_settings(session_factory: async_sessionmaker[AsyncSession]) -> PlayerSettings:
    return PlayerSettings(SqlPlayerRepository(session_factory))


async def load_players_with_timezone(
    session_factory: async_sessionmaker[AsyncSession],
) -> list[Player]:
    return await SqlPlayerRepository(session_factory).with_timezone()


async def load_accounts(
    session_factory: async_sessionmaker[AsyncSession], user_id: int
) -> list[PlatformAccount]:
    return await SqlPlayerRepository(session_factory).accounts(user_id)
