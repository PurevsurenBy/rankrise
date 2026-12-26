from collections.abc import Collection, Mapping, Sequence
from datetime import date

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.game.adapters.orm import RestDayRow, XpAwardRow
from rankrise.game.domain.awards import (
    CLEAR_SOURCE,
    PENALTY_CLEAR_SOURCE,
    PENALTY_SOURCE,
    Award,
)
from rankrise.game.domain.rest import Cover


async def _total_xp(session: AsyncSession, user_id: int, through: date | None = None) -> int:
    query = select(func.sum(XpAwardRow.xp)).where(XpAwardRow.user_id == user_id)
    if through is not None:
        query = query.where(XpAwardRow.day <= through)
    return int(await session.scalar(query) or 0)


class SqlAwardRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def replace_day(
        self, user_id: int, day: date, awards: Sequence[Award], *, penalty: bool = False
    ) -> tuple[int, int]:
        replaced = (
            XpAwardRow.source == PENALTY_CLEAR_SOURCE
            if penalty
            else XpAwardRow.source.not_in((PENALTY_SOURCE, PENALTY_CLEAR_SOURCE))
        )
        async with self._session_factory() as session, session.begin():
            # Two quick taps are handled at the same time: let one finish before the other.
            await session.execute(select(func.pg_advisory_xact_lock(user_id)))
            before = await _total_xp(session, user_id)
            await session.execute(
                delete(XpAwardRow).where(
                    XpAwardRow.user_id == user_id,
                    XpAwardRow.day == day,
                    replaced,
                )
            )
            session.add_all(
                XpAwardRow(
                    user_id=user_id, day=day, source=award.source, xp=award.xp, stat=award.stat
                )
                for award in awards
            )
            await session.flush()
            return before, await _total_xp(session, user_id)

    async def total_xp(self, user_id: int, through: date | None = None) -> int:
        async with self._session_factory() as session:
            return await _total_xp(session, user_id, through)

    async def xp_earned(self, user_id: int, day: date) -> int:
        async with self._session_factory() as session:
            earned = await session.scalar(
                select(func.sum(XpAwardRow.xp)).where(
                    XpAwardRow.user_id == user_id, XpAwardRow.day == day, XpAwardRow.xp > 0
                )
            )
            return int(earned or 0)

    async def take_xp(self, user_id: int, day: date, xp: int) -> None:
        async with self._session_factory() as session, session.begin():
            await session.execute(
                insert(XpAwardRow)
                .values(user_id=user_id, day=day, source=PENALTY_SOURCE, xp=-xp)
                .on_conflict_do_nothing()
            )

    async def xp_taken(self, user_id: int, day: date) -> int:
        async with self._session_factory() as session:
            row = await session.get(XpAwardRow, (user_id, day, PENALTY_SOURCE))
            return 0 if row is None else -row.xp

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


class SqlRestRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def covered_days(self, user_id: int) -> Mapping[date, Cover]:
        async with self._session_factory() as session:
            rows = await session.scalars(select(RestDayRow).where(RestDayRow.user_id == user_id))
            return {row.day: Cover(row.cover) for row in rows}

    async def cover(self, user_id: int, days: Sequence[date], cover: Cover) -> None:
        statement = insert(RestDayRow).values(
            [{"user_id": user_id, "day": day, "cover": cover.value} for day in days]
        )
        async with self._session_factory() as session, session.begin():
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=[RestDayRow.user_id, RestDayRow.day],
                    set_={"cover": statement.excluded.cover},
                )
            )

    async def uncover_from(self, user_id: int, day: date) -> None:
        async with self._session_factory() as session, session.begin():
            await session.execute(
                delete(RestDayRow).where(RestDayRow.user_id == user_id, RestDayRow.day >= day)
            )
