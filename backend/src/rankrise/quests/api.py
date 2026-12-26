"""Public interface of the quests context."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.quests.adapters.jobs import build_end_of_day_blueprint
from rankrise.quests.adapters.repository import (
    SqlExclusionRepository,
    SqlPenaltyRepository,
    SqlProgressRepository,
)
from rankrise.quests.application.penalty import DayRecords, EndOfDay, PenaltyQuests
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
    "build_end_of_day",
    "build_end_of_day_blueprint",
    "build_penalty_quests",
    "build_quest_log",
]


def build_assigned_tasks(session_factory: async_sessionmaker[AsyncSession]) -> AssignedTasks:
    return AssignedTasks(SqlExclusionRepository(session_factory))


def build_quest_log(session_factory: async_sessionmaker[AsyncSession]) -> QuestLog:
    return QuestLog(build_assigned_tasks(session_factory), SqlProgressRepository(session_factory))


def build_penalty_quests(session_factory: async_sessionmaker[AsyncSession]) -> PenaltyQuests:
    return PenaltyQuests(
        build_assigned_tasks(session_factory), SqlPenaltyRepository(session_factory)
    )


def build_end_of_day(
    session_factory: async_sessionmaker[AsyncSession], records: DayRecords
) -> EndOfDay:
    return EndOfDay(
        build_assigned_tasks(session_factory), SqlPenaltyRepository(session_factory), records
    )
