"""How fit a player says they are, which makes their exercises easier or harder."""

from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum

from rankrise.quests.domain.catalog import Stat, Task


class FitnessLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# Percent of a task's target in tasks.toml.
PERCENT = {FitnessLevel.LOW: 50, FitnessLevel.MEDIUM: 100, FitnessLevel.HIGH: 150}


@dataclass(frozen=True, slots=True)
class Fitness:
    strength: FitnessLevel
    endurance: FitnessLevel

    def percent(self, task: Task) -> int:
        """Only exercise depends on fitness: not reading, and not water either."""
        if not task.physical:
            return 100
        return PERCENT[self.strength if task.stat is Stat.STRENGTH else self.endurance]


def personal_targets(tasks: Collection[Task], fitness: Fitness | None) -> dict[str, int]:
    """The player's target per task key at the lowest rank. Without an answer, the usual ones."""
    return {
        task.key: task.scaled(fitness.percent(task) if fitness else 100).target for task in tasks
    }
