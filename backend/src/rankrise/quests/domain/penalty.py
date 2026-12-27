"""The Penalty Quest that follows a missed Daily Quest: one easy task, once more."""

from collections.abc import Collection
from dataclasses import dataclass, replace
from datetime import date

from rankrise.quests.domain.catalog import CATALOG, Task
from rankrise.quests.domain.progress import TaskProgress

# Easiest first. Tasks that make no sense twice a day, such as water or sleep, are left out.
# Must hold more tasks than a player can exclude.
PENALTY_ORDER = ("push_ups", "squats", "meditation", "reading", "walk", "deep_work")

# After this many days in a row with nothing recorded, the player is away: no more penalties.
AWAY_AFTER = 7


@dataclass(frozen=True, slots=True)
class Penalty:
    """One Penalty Quest. The target stays as issued, even if the catalog changes."""

    task_key: str
    target: int
    done: int = 0

    @property
    def progress(self) -> TaskProgress:
        [task] = [task for task in CATALOG if task.key == self.task_key]
        return TaskProgress(replace(task, target=self.target), self.done)


@dataclass(frozen=True, slots=True)
class ClosedDays:
    """How far a player's days are closed, and how many of the last ones had nothing recorded."""

    through: date
    missed_in_a_row: int = 0

    @property
    def away(self) -> bool:
        return self.missed_in_a_row >= AWAY_AFTER


def pick_penalty(assigned: Collection[Task], excluded: Collection[Task]) -> Penalty:
    """The easiest of the player's tasks, or of all they can do if none of theirs fits.

    One that is not theirs keeps its lowest target: they may not be used to it.
    """
    fitting = [task for task in assigned if task.key in PENALTY_ORDER] or [
        task for task in CATALOG if task.key in PENALTY_ORDER and task not in excluded
    ]
    easiest = min(fitting, key=lambda task: PENALTY_ORDER.index(task.key))
    return Penalty(easiest.key, easiest.target or 1)
