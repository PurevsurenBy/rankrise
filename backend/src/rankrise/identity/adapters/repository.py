from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.identity.adapters.orm import IdentityRow, InviteRow, UserRow
from rankrise.identity.domain.model import Invite, PlatformAccount, Player, Provider


def _to_player(row: UserRow) -> Player:
    return Player(
        user_id=row.id,
        display_name=row.display_name,
        timezone=row.timezone,
        timezone_confirmed=row.timezone_confirmed,
    )


async def _insert_player(
    session: AsyncSession,
    account: PlatformAccount,
    display_name: str,
    timezone: str,
    now: datetime,
) -> UserRow:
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
    return user


class SqlPlayerRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def with_timezone(self) -> list[Player]:
        """Every player who has picked their timezone."""
        async with self._session_factory() as session:
            rows = await session.scalars(select(UserRow).where(UserRow.timezone_confirmed))
            return [_to_player(row) for row in rows]

    async def accounts(self, user_id: int) -> list[PlatformAccount]:
        async with self._session_factory() as session:
            rows = await session.scalars(select(IdentityRow).where(IdentityRow.user_id == user_id))
            return [PlatformAccount(Provider(row.provider), row.external_id) for row in rows]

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
                user = await _insert_player(session, account, display_name, timezone, now)
            return _to_player(user)
        except IntegrityError:
            # A concurrent /start registered the same identity first; use that player.
            existing = await self.find_by_account(account)
            if existing is None:
                raise
            return existing

    async def create_with_invite(
        self, code: str, account: PlatformAccount, display_name: str, timezone: str, now: datetime
    ) -> Player | None:
        try:
            async with self._session_factory() as session, session.begin():
                # The row lock makes others with the same code wait, and then count again.
                invite_id = await session.scalar(
                    update(InviteRow)
                    .where(
                        InviteRow.code == code,
                        InviteRow.players < InviteRow.max_players,
                        InviteRow.expires_at > now,
                    )
                    .values(players=InviteRow.players + 1)
                    .returning(InviteRow.id)
                )
                if invite_id is not None:
                    user = await _insert_player(session, account, display_name, timezone, now)
                    # Fail here, not on commit, if this account is already registered.
                    await session.flush()
                    return _to_player(user)
        except IntegrityError:
            pass  # already registered; the rollback gives the place on the invite back
        # Either the code is no good, or a concurrent /start registered this account first.
        return await self.find_by_account(account)

    async def set_timezone(self, account: PlatformAccount, timezone: str) -> Player | None:
        async with self._session_factory() as session, session.begin():
            row = await session.scalar(
                update(UserRow)
                .where(
                    UserRow.id == IdentityRow.user_id,
                    IdentityRow.provider == account.provider.value,
                    IdentityRow.external_id == account.external_id,
                )
                .values(timezone=timezone, timezone_confirmed=True)
                .returning(UserRow)
            )
            return _to_player(row) if row is not None else None


class SqlInviteRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def add(self, invite: Invite, now: datetime) -> None:
        async with self._session_factory() as session, session.begin():
            if invite.max_players > 1:
                await session.execute(
                    update(InviteRow)
                    .where(InviteRow.max_players > 1, InviteRow.expires_at > now)
                    .values(expires_at=now)
                )
            session.add(
                InviteRow(
                    code=invite.code,
                    created_at=now,
                    expires_at=invite.expires_at,
                    max_players=invite.max_players,
                )
            )
