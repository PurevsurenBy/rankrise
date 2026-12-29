"""How the System picks a player's four tasks for a week (game design, Task assignment)."""

import hashlib
from collections.abc import Collection, Mapping
from dataclasses import replace
from datetime import date, timedelta

from rankrise.quests.domain.catalog import ACTIVE_TASKS, CATALOG, Task

DAILY_TASK_COUNT = 4
MAX_EXCLUSIONS = 8  # room for every physical task, e.g. for an injured player


def week_start(day: date) -> date:
    """The Monday of a day's week."""
    return day - timedelta(days=day.weekday())


def current_targets() -> dict[str, int]:
    """What a week that begins now can be made of: the base target per task key."""
    return {task.key: task.target for task in ACTIVE_TASKS}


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
    # One physical task first, then one task per stat, then whatever is left.
    picked = [task for task in candidates if task.physical][:1]
    for task in candidates:
        if task.stat not in {chosen.stat for chosen in picked}:
            picked.append(task)
    picked += [task for task in candidates if task not in picked]
    picked = picked[:DAILY_TASK_COUNT]
    return tuple(task for task in offered if task in picked)
