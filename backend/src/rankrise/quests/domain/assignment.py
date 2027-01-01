"""How the System picks a player's four tasks for a day (game design, Task assignment)."""

import hashlib
from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from datetime import date

from rankrise.quests.domain.catalog import ACTIVE_TASKS, CATALOG, Stat, Task

DAILY_TASK_COUNT = 4
DAILY_EXERCISE_COUNT = 2


@dataclass(frozen=True, slots=True)
class DayStart:
    """What a player's day began with. It stays as it was, so a quest never changes by itself."""

    targets: Mapping[str, int]  # the tasks to pick from, with the player's target per key
    yesterday: Collection[str] = ()  # the keys of the tasks the day before had


def available_tasks(
    equipment: Collection[str], tasks: Collection[Task] = ACTIVE_TASKS
) -> tuple[Task, ...]:
    """The tasks for a player who has this equipment, by key. Most tasks need none."""
    return tuple(task for task in tasks if task.equipment is None or task.equipment in equipment)


def max_exclusions(available: Collection[Task]) -> int:
    """Room for every physical task, e.g. for an injured player."""
    return sum(task.physical for task in available)


def exclusions_among(available: Collection[Task], keys: Collection[str]) -> tuple[Task, ...]:
    """The tasks a player excluded, of those available to them.

    They may have excluded more when they had more to choose from. Every physical one
    counts, because there is always room for those; others only while there is room left.
    So there are always enough tasks left for a quest.
    """
    excluded = [task for task in available if task.key in keys]
    first = sorted(excluded, key=lambda task: not task.physical)[: max_exclusions(available)]
    return tuple(task for task in excluded if task in first)


def _varied(tasks: Collection[Task]) -> list[Task]:
    """The same tasks, with the first one of each stat in front."""
    first: dict[Stat, Task] = {}
    for task in tasks:
        first.setdefault(task.stat, task)
    return [*first.values(), *(task for task in tasks if task is not first[task.stat])]


def _pick(shuffled: Collection[Task]) -> list[Task]:
    """The first strength and endurance exercise, and the first two calm tasks of different stats.

    If the player's limits leave too few of one kind, the other fills up.
    """
    exercises = _varied([task for task in shuffled if task.physical])
    calm = _varied([task for task in shuffled if not task.physical])
    in_order = (*exercises[:DAILY_EXERCISE_COUNT], *calm, *exercises[DAILY_EXERCISE_COUNT:])
    return list(in_order[:DAILY_TASK_COUNT])


def assign_tasks(
    user_id: int, day: date, start: DayStart, excluded: Collection[Task]
) -> tuple[Task, ...]:
    """A player's four tasks for a day.

    The player and the day shuffle the tasks, always in the same way, so excluding a task
    leaves the order of the others alone, and allowing it again brings it back. Yesterday's
    tasks go last: they only return if the player's limits leave nothing else.
    """
    excluded_keys = {task.key for task in excluded}

    def order(task: Task) -> tuple[bool, bytes]:
        shuffled = hashlib.sha256(f"{user_id}:{day}:{task.key}".encode()).digest()
        return task.key in start.yesterday, shuffled

    offered = [
        replace(task, target=start.targets[task.key])
        for task in CATALOG
        if task.key in start.targets and task.key not in excluded_keys
    ]
    picked = _pick(sorted(offered, key=order))
    return tuple(task for task in offered if task in picked)
