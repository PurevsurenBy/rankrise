from collections.abc import Mapping, Sequence
from datetime import date

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.quests.adapters.orm import (
    ClosedDaysRow,
    DailyTasksRow,
    PenaltyQuestRow,
    PlayerEquipmentRow,
    PlayerFitnessRow,
    TaskExclusionsRow,
    TaskProgressRow,
)
from rankrise.quests.domain.assignment import DayStart
from rankrise.quests.domain.fitness import Fitness, FitnessLevel
from rankrise.quests.domain.penalty import ClosedDays, Penalty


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


class SqlEquipmentRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def load(self, user_id: int) -> Sequence[str] | None:
        async with self._session_factory() as session:
            row = await session.get(PlayerEquipmentRow, user_id)
            return None if row is None else row.equipment_keys

    async def save(self, user_id: int, equipment_keys: Sequence[str]) -> None:
        values = {"equipment_keys": list(equipment_keys)}
        async with self._session_factory() as session, session.begin():
            await session.execute(
                insert(PlayerEquipmentRow)
                .values(user_id=user_id, **values)
                .on_conflict_do_update(index_elements=[PlayerEquipmentRow.user_id], set_=values)
            )


class SqlFitnessRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def load(self, user_id: int) -> Fitness | None:
        async with self._session_factory() as session:
            row = await session.get(PlayerFitnessRow, user_id)
        if row is None:
            return None
        return Fitness(FitnessLevel(row.strength), FitnessLevel(row.endurance))

    async def save(self, user_id: int, fitness: Fitness) -> None:
        values = {"strength": fitness.strength.value, "endurance": fitness.endurance.value}
        async with self._session_factory() as session, session.begin():
            await session.execute(
                insert(PlayerFitnessRow)
                .values(user_id=user_id, **values)
                .on_conflict_do_update(index_elements=[PlayerFitnessRow.user_id], set_=values)
            )


class SqlDayRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def load(self, user_id: int, day: date) -> DayStart | None:
        async with self._session_factory() as session:
            row = await session.get(DailyTasksRow, (user_id, day))
            return None if row is None else DayStart(row.targets, row.yesterday)

    async def begin(self, user_id: int, day: date, start: DayStart) -> DayStart:
        values = {"targets": dict(start.targets), "yesterday": list(start.yesterday)}
        async with self._session_factory() as session, session.begin():
            # The bot and the worker may both try: the first one counts.
            await session.execute(
                insert(DailyTasksRow)
                .values(user_id=user_id, day=day, **values)
                .on_conflict_do_nothing()
            )
            row = await session.get_one(DailyTasksRow, (user_id, day))
            return DayStart(row.targets, row.yesterday)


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

    async def closed(self, user_id: int) -> ClosedDays | None:
        async with self._session_factory() as session:
            row = await session.get(ClosedDaysRow, user_id)
            return None if row is None else ClosedDays(row.through, row.missed_in_a_row)

    async def close(self, user_id: int, closed: ClosedDays) -> None:
        values = {"through": closed.through, "missed_in_a_row": closed.missed_in_a_row}
        async with self._session_factory() as session, session.begin():
            await session.execute(
                insert(ClosedDaysRow)
                .values(user_id=user_id, **values)
                .on_conflict_do_update(index_elements=[ClosedDaysRow.user_id], set_=values)
            )
