from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.quests.adapters.orm import TaskExclusionsRow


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
