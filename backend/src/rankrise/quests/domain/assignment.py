"""How the System picks a player's four tasks for a week (game design, Task assignment)."""

import hashlib
from collections.abc import Collection
from datetime import date

from rankrise.quests.domain.catalog import CATALOG, Task

DAILY_TASK_COUNT = 4
MAX_EXCLUSIONS = 4


def assign_tasks(user_id: int, day: date, excluded: Collection[Task]) -> tuple[Task, ...]:
    """The same four tasks for every day of a week, from Monday to Sunday.

    The player and the week shuffle the catalog, always in the same way, so nothing has
    to be stored or scheduled, and excluding a task leaves the order of the others alone.
    """
    year, week, _ = day.isocalendar()

    def shuffled(task: Task) -> bytes:
        return hashlib.sha256(f"{user_id}:{year}-{week}:{task.key}".encode()).digest()

    candidates = sorted((task for task in CATALOG if task not in excluded), key=shuffled)
    # One physical task first, then one task per stat, then whatever is left.
    picked = [task for task in candidates if task.physical][:1]
    for task in candidates:
        if task.stat not in {chosen.stat for chosen in picked}:
            picked.append(task)
    picked += [task for task in candidates if task not in picked]
    picked = picked[:DAILY_TASK_COUNT]
    return tuple(task for task in CATALOG if task in picked)
