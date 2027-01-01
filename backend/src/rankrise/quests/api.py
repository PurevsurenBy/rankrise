"""Public interface of the quests context."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.quests.adapters.jobs import build_end_of_day_blueprint
from rankrise.quests.adapters.repository import (
    SqlEquipmentRepository,
    SqlExclusionRepository,
    SqlFitnessRepository,
    SqlPenaltyRepository,
    SqlProgressRepository,
    SqlWeekRepository,
)
from rankrise.quests.application.penalty import DayRecords, EndOfDay, PenaltyQuests
from rankrise.quests.application.progress import QuestLog
from rankrise.quests.application.tasks import AssignedTasks, Ranks
from rankrise.quests.domain.assignment import max_exclusions
from rankrise.quests.domain.catalog import ACTIVE_TASKS, CATALOG, EQUIPMENT, Equipment, Stat, Task
from rankrise.quests.domain.fitness import Fitness, FitnessLevel
from rankrise.quests.domain.progress import TaskProgress

__all__ = [
    "ACTIVE_TASKS",
    "CATALOG",
    "EQUIPMENT",
    "Equipment",
    "Fitness",
    "FitnessLevel",
    "Stat",
    "Task",
    "TaskProgress",
    "build_assigned_tasks",
    "build_end_of_day",
    "build_end_of_day_blueprint",
    "build_penalty_quests",
    "build_quest_log",
    "max_exclusions",
]


def build_assigned_tasks(
    session_factory: async_sessionmaker[AsyncSession], ranks: Ranks
) -> AssignedTasks:
    return AssignedTasks(
        SqlExclusionRepository(session_factory),
        SqlEquipmentRepository(session_factory),
        SqlFitnessRepository(session_factory),
        SqlWeekRepository(session_factory),
        ranks,
    )


def build_quest_log(session_factory: async_sessionmaker[AsyncSession], ranks: Ranks) -> QuestLog:
    return QuestLog(
        build_assigned_tasks(session_factory, ranks), SqlProgressRepository(session_factory)
    )


def build_penalty_quests(
    session_factory: async_sessionmaker[AsyncSession], ranks: Ranks
) -> PenaltyQuests:
    return PenaltyQuests(
        build_assigned_tasks(session_factory, ranks), SqlPenaltyRepository(session_factory)
    )


def build_end_of_day(
    session_factory: async_sessionmaker[AsyncSession], records: DayRecords
) -> EndOfDay:
    return EndOfDay(
        build_assigned_tasks(session_factory, records),
        SqlPenaltyRepository(session_factory),
        records,
    )
