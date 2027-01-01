"""How the System picks a player's four tasks for a week (game design, Task assignment)."""

import hashlib
from collections.abc import Collection, Mapping
from dataclasses import replace
from datetime import date, timedelta

from rankrise.quests.domain.catalog import ACTIVE_TASKS, CATALOG, Stat, Task

DAILY_TASK_COUNT = 4
DAILY_EXERCISE_COUNT = 2


def week_start(day: date) -> date:
    """The Monday of a day's week."""
    return day - timedelta(days=day.weekday())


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
    """A strength and an endurance exercise, and two calm tasks of different stats.

    If the player's limits leave too few of one kind, the other fills up.
    """
    exercises = _varied([task for task in shuffled if task.physical])
    calm = _varied([task for task in shuffled if not task.physical])
    in_order = (*exercises[:DAILY_EXERCISE_COUNT], *calm, *exercises[DAILY_EXERCISE_COUNT:])
    return list(in_order[:DAILY_TASK_COUNT])


def assign_tasks(
    user_id: int, day: date, targets: Mapping[str, int], excluded: Collection[Task]
) -> tuple[Task, ...]:
    """The same four tasks for every day of a week, from Monday to Sunday.

    `targets` are the tasks to pick from, as saved when the week began, so a change of the
    catalog leaves the week alone. The player and the week shuffle them, always in the
    same way, so excluding a task leaves the order of the others alone, and allowing it
    again brings it back.
    """
    year, week, _ = day.isocalendar()
    excluded_keys = {task.key for task in excluded}

    def shuffled(task: Task) -> bytes:
        return hashlib.sha256(f"{user_id}:{year}-{week}:{task.key}".encode()).digest()

    offered = [
        replace(task, target=targets[task.key])
        for task in CATALOG
        if task.key in targets and task.key not in excluded_keys
    ]
    candidates = sorted(offered, key=shuffled)
    picked = _pick(candidates)
    return tuple(task for task in offered if task in picked)
