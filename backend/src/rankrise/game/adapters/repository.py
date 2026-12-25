from collections.abc import Collection, Mapping, Sequence
from datetime import date

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.game.adapters.orm import XpAwardRow
from rankrise.game.domain.awards import CLEAR_SOURCE, Award


async def _total_xp(session: AsyncSession, user_id: int) -> int:
    total = await session.scalar(
        select(func.coalesce(func.sum(XpAwardRow.xp), 0)).where(XpAwardRow.user_id == user_id)
    )
    return int(total or 0)


class SqlAwardRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def replace_day(
        self, user_id: int, day: date, awards: Sequence[Award]
    ) -> tuple[int, int]:
        async with self._session_factory() as session, session.begin():
            # Two quick taps are handled at the same time: let one finish before the other.
            await session.execute(select(func.pg_advisory_xact_lock(user_id)))
            before = await _total_xp(session, user_id)
            await session.execute(
                delete(XpAwardRow).where(XpAwardRow.user_id == user_id, XpAwardRow.day == day)
            )
            session.add_all(
                XpAwardRow(
                    user_id=user_id, day=day, source=award.source, xp=award.xp, stat=award.stat
                )
                for award in awards
            )
            await session.flush()
            return before, await _total_xp(session, user_id)

    async def total_xp(self, user_id: int) -> int:
        async with self._session_factory() as session:
            return await _total_xp(session, user_id)

    async def stats(self, user_id: int) -> Mapping[str, int]:
        async with self._session_factory() as session:
            rows = await session.execute(
                select(XpAwardRow.stat, func.count())
                .where(XpAwardRow.user_id == user_id, XpAwardRow.stat.is_not(None))
                .group_by(XpAwardRow.stat)
            )
            return {stat: points for stat, points in rows if stat is not None}

    async def cleared_days(self, user_id: int) -> Collection[date]:
        async with self._session_factory() as session:
            days = await session.scalars(
                select(XpAwardRow.day).where(
                    XpAwardRow.user_id == user_id, XpAwardRow.source == CLEAR_SOURCE
                )
            )
            return set(days)
