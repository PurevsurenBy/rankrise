"""The tasks a Daily Quest can be made of. Numbers are tunable (game design)."""

from dataclasses import dataclass, replace
from enum import StrEnum

GROWTH_PER_RANK = 15  # percent of the base target


class Stat(StrEnum):
    STRENGTH = "strength"
    VITALITY = "vitality"
    INTELLECT = "intellect"
    FOCUS = "focus"
    SPIRIT = "spirit"


@dataclass(frozen=True, slots=True)
class Task:
    key: str  # stored in the database: never change it
    name: str
    stat: Stat
    target: int | None = None  # at the lowest rank; None for tasks that are simply done or not
    unit: str = ""
    physical: bool = False
    step: int = 1  # progress is recorded in multiples of this
    ceiling: int | None = None  # the target never grows beyond this

    @property
    def goal(self) -> str:
        """Name and target, e.g. "Walk · 20 min"."""
        if self.target is None:
            return self.name
        return f"{self.name} · {self.target} {self.unit}".rstrip()

    def at_rank(self, rank: int) -> Task:
        """The task with the target of a rank, counted from 0. Rounded to the nearest step."""
        if self.target is None:
            return self
        grown = self.target * (100 + GROWTH_PER_RANK * rank)
        steps = (2 * grown + 100 * self.step) // (200 * self.step)  # halves round up
        target = max(steps, 1) * self.step
        return replace(self, target=target if self.ceiling is None else min(target, self.ceiling))


# Add new tasks at the end: buttons already sent to players refer to tasks by position.
CATALOG = (
    Task("push_ups", "Push-ups", Stat.STRENGTH, 20, physical=True, step=5, ceiling=100),
    Task("squats", "Squats", Stat.STRENGTH, 30, physical=True, step=5, ceiling=150),
    Task("walk", "Walk", Stat.VITALITY, 20, "min", physical=True, step=5, ceiling=90),
    Task("water", "Water", Stat.VITALITY, 6, "glasses", ceiling=10),
    Task("sleep_on_time", "Sleep on time", Stat.VITALITY),
    Task("reading", "Reading", Stat.INTELLECT, 15, "min", step=5, ceiling=90),
    Task("deep_work", "Deep work", Stat.FOCUS, 30, "min", step=5, ceiling=180),
    Task("no_phone_first_hour", "No phone in the first hour", Stat.FOCUS),
    Task("meditation", "Meditation", Stat.SPIRIT, 5, "min", ceiling=30),
    Task("journal", "Journal", Stat.SPIRIT),
)
