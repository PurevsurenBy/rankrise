"""Public interface of the quests context."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.quests.adapters.repository import SqlExclusionRepository, SqlProgressRepository
from rankrise.quests.application.progress import QuestLog
from rankrise.quests.application.tasks import AssignedTasks
from rankrise.quests.domain.assignment import MAX_EXCLUSIONS
from rankrise.quests.domain.catalog import CATALOG, Stat, Task
from rankrise.quests.domain.progress import TaskProgress

__all__ = [
    "CATALOG",
    "MAX_EXCLUSIONS",
    "Stat",
    "Task",
    "TaskProgress",
    "build_assigned_tasks",
    "build_quest_log",
]


def build_assigned_tasks(session_factory: async_sessionmaker[AsyncSession]) -> AssignedTasks:
    return AssignedTasks(SqlExclusionRepository(session_factory))


def build_quest_log(session_factory: async_sessionmaker[AsyncSession]) -> QuestLog:
    return QuestLog(build_assigned_tasks(session_factory), SqlProgressRepository(session_factory))
