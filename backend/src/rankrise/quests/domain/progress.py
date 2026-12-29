"""How far a player is with each task of a day."""

from dataclasses import dataclass

from rankrise.quests.domain.catalog import Task


@dataclass(frozen=True, slots=True)
class TaskProgress:
    task: Task
    done: int = 0

    @property
    def full(self) -> int:
        """The amount that completes the task."""
        return self.task.target

    @property
    def complete(self) -> bool:
        return self.done >= self.full

    @property
    def summary(self) -> str:
        """Name and progress, e.g. "Walk · 5 of 20 min"."""
        if self.complete or self.done == 0:
            return self.task.goal
        return f"{self.task.name} · {self.done} of {self.task.target} {self.task.unit}".rstrip()

    @property
    def choices(self) -> tuple[int, ...]:
        """The totals a player can record, from nothing to the full amount."""
        return (*range(0, self.full, self.task.step), self.full)
