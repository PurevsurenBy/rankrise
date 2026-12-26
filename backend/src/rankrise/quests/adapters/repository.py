from collections.abc import Mapping, Sequence
from datetime import date

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.quests.adapters.orm import (
    ClosedDaysRow,
    PenaltyQuestRow,
    TaskExclusionsRow,
    TaskProgressRow,
)
from rankrise.quests.domain.penalty import Penalty


class SqlExclusionRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def load(self, user_id: int) -> Sequence[str] | None:
        async with self._session_factory() as session:
            return await session.scalar(
                select(TaskExclusionsRow.task_keys).where(TaskExclusionsRow.user_id == user_id)
            )

    async def save(self, user_id: int, task_keys: Sequence[str]) -> None:
        async with self._session_factory() as session, session.begin():
            await session.execute(
                insert(TaskExclusionsRow)
                .values(user_id=user_id, task_keys=list(task_keys))
                .on_conflict_do_update(
                    index_elements=[TaskExclusionsRow.user_id],
                    set_={"task_keys": list(task_keys)},
                )
            )


class SqlProgressRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def load(self, user_id: int, day: date) -> Mapping[str, int]:
        async with self._session_factory() as session:
            rows = await session.scalars(
                select(TaskProgressRow).where(
                    TaskProgressRow.user_id == user_id, TaskProgressRow.day == day
                )
            )
            return {row.task_key: row.done for row in rows}

    async def save(self, user_id: int, day: date, task_key: str, done: int) -> None:
        async with self._session_factory() as session, session.begin():
            await session.execute(
                insert(TaskProgressRow)
                .values(user_id=user_id, day=day, task_key=task_key, done=done)
                .on_conflict_do_update(
                    index_elements=[
                        TaskProgressRow.user_id,
                        TaskProgressRow.day,
                        TaskProgressRow.task_key,
                    ],
                    set_={"done": done},
                )
            )


class SqlPenaltyRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def load(self, user_id: int, day: date) -> Penalty | None:
        async with self._session_factory() as session:
            row = await session.get(PenaltyQuestRow, (user_id, day))
            return None if row is None else Penalty(row.task_key, row.target, row.done)

    async def issue(self, user_id: int, day: date, penalty: Penalty) -> None:
        async with self._session_factory() as session, session.begin():
            await session.execute(
                insert(PenaltyQuestRow)
                .values(
                    user_id=user_id,
                    day=day,
                    task_key=penalty.task_key,
                    target=penalty.target,
                    done=penalty.done,
                )
                .on_conflict_do_nothing()
            )

    async def replace(self, user_id: int, day: date, penalty: Penalty) -> None:
        async with self._session_factory() as session, session.begin():
            await session.execute(
                update(PenaltyQuestRow)
                .where(PenaltyQuestRow.user_id == user_id, PenaltyQuestRow.day == day)
                .values(task_key=penalty.task_key, target=penalty.target, done=penalty.done)
            )

    async def closed_through(self, user_id: int) -> date | None:
        async with self._session_factory() as session:
            return await session.scalar(
                select(ClosedDaysRow.through).where(ClosedDaysRow.user_id == user_id)
            )

    async def close(self, user_id: int, day: date) -> None:
        async with self._session_factory() as session, session.begin():
            await session.execute(
                insert(ClosedDaysRow)
                .values(user_id=user_id, through=day)
                .on_conflict_do_update(
                    index_elements=[ClosedDaysRow.user_id], set_={"through": day}
                )
            )
