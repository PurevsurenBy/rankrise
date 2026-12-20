from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.identity.adapters.orm import IdentityRow, UserRow
from rankrise.identity.domain.model import PlatformAccount, Player


def _to_player(row: UserRow) -> Player:
    return Player(user_id=row.id, display_name=row.display_name, timezone=row.timezone)


class SqlPlayerRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def find_by_account(self, account: PlatformAccount) -> Player | None:
        async with self._session_factory() as session:
            row = await session.scalar(
                select(UserRow)
                .join(IdentityRow, IdentityRow.user_id == UserRow.id)
                .where(
                    IdentityRow.provider == account.provider.value,
                    IdentityRow.external_id == account.external_id,
                )
            )
        return _to_player(row) if row is not None else None

    async def create(
        self, account: PlatformAccount, display_name: str, timezone: str, now: datetime
    ) -> Player:
        try:
            async with self._session_factory() as session, session.begin():
                user = UserRow(display_name=display_name, timezone=timezone, created_at=now)
                session.add(user)
                await session.flush()
                session.add(
                    IdentityRow(
                        user_id=user.id,
                        provider=account.provider.value,
                        external_id=account.external_id,
                        created_at=now,
                    )
                )
            return _to_player(user)
        except IntegrityError:
            # A concurrent /start registered the same identity first; use that player.
            existing = await self.find_by_account(account)
            if existing is None:
                raise
            return existing
