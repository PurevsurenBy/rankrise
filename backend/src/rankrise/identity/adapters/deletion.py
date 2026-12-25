from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import Select, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.identity.adapters.orm import IdentityRow, TombstoneRow, UserRow
from rankrise.identity.domain.deletion import TOMBSTONE_RETENTION, IdentityHasher, Tombstone
from rankrise.identity.domain.model import PlatformAccount, Provider


def _account(row: IdentityRow) -> PlatformAccount:
    return PlatformAccount(Provider(row.provider), row.external_id)


async def _bury(session: AsyncSession, tombstones: Sequence[Tombstone]) -> None:
    """Store tombstones, keeping the latest deletion time of an account deleted twice."""
    for tombstone in tombstones:
        statement = insert(TombstoneRow).values(
            identity_hash=tombstone.identity_hash, deleted_at=tombstone.deleted_at
        )
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=[TombstoneRow.identity_hash],
                set_={
                    "deleted_at": func.greatest(
                        TombstoneRow.deleted_at, statement.excluded.deleted_at
                    )
                },
            )
        )


class SqlDeletionRepository:
    """Deletes through `users`: every table with player data must cascade from it."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def is_registered(self, account: PlatformAccount) -> bool:
        async with self._session_factory() as session:
            return await session.scalar(self._user_id(account)) is not None

    async def delete(self, account: PlatformAccount, hasher: IdentityHasher, now: datetime) -> bool:
        async with self._session_factory() as session, session.begin():
            user_id = await session.scalar(self._user_id(account))
            if user_id is None:
                return False
            identities = await session.scalars(
                select(IdentityRow).where(IdentityRow.user_id == user_id)
            )
            await _bury(session, [Tombstone(hasher(_account(row)), now) for row in identities])
            await session.execute(delete(UserRow).where(UserRow.id == user_id))
        return True

    async def tombstones(self) -> list[Tombstone]:
        async with self._session_factory() as session:
            rows = await session.scalars(select(TombstoneRow))
            return [Tombstone(row.identity_hash, row.deleted_at) for row in rows]

    async def add_tombstones(self, tombstones: Sequence[Tombstone]) -> None:
        async with self._session_factory() as session, session.begin():
            await _bury(session, tombstones)

    async def forget_old_tombstones(self, now: datetime) -> None:
        async with self._session_factory() as session, session.begin():
            await session.execute(
                delete(TombstoneRow).where(TombstoneRow.deleted_at < now - TOMBSTONE_RETENTION)
            )

    async def purge_tombstoned(self, hasher: IdentityHasher) -> int:
        async with self._session_factory() as session, session.begin():
            deleted_at = {
                row.identity_hash: row.deleted_at
                for row in await session.scalars(select(TombstoneRow))
            }
            user_ids = set()
            for identity in await session.scalars(select(IdentityRow)):
                deleted = deleted_at.get(hasher(_account(identity)))
                # An account registered again after its deletion is a new player: keep it.
                if deleted is not None and identity.created_at <= deleted:
                    user_ids.add(identity.user_id)
            await session.execute(delete(UserRow).where(UserRow.id.in_(user_ids)))
        return len(user_ids)

    @staticmethod
    def _user_id(account: PlatformAccount) -> Select[int]:
        return select(IdentityRow.user_id).where(
            IdentityRow.provider == account.provider.value,
            IdentityRow.external_id == account.external_id,
        )
