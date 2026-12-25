"""Public interface of the quests context."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.quests.adapters.repository import SqlExclusionRepository
from rankrise.quests.application.tasks import AssignedTasks
from rankrise.quests.domain.assignment import MAX_EXCLUSIONS
from rankrise.quests.domain.catalog import CATALOG, Task

__all__ = ["CATALOG", "MAX_EXCLUSIONS", "Task", "build_assigned_tasks"]


def build_assigned_tasks(session_factory: async_sessionmaker[AsyncSession]) -> AssignedTasks:
    return AssignedTasks(SqlExclusionRepository(session_factory))
