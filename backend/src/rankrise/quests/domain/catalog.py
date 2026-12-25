"""The tasks a Daily Quest can be made of. Numbers are tunable (game design)."""

from dataclasses import dataclass
from enum import StrEnum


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
    target: int | None = None  # None for tasks that are simply done or not
    unit: str = ""
    physical: bool = False
    step: int = 1  # progress is recorded in multiples of this

    @property
    def goal(self) -> str:
        """Name and target, e.g. "Walk · 20 min"."""
        if self.target is None:
            return self.name
        return f"{self.name} · {self.target} {self.unit}".rstrip()


# Add new tasks at the end: buttons already sent to players refer to tasks by position.
CATALOG = (
    Task("push_ups", "Push-ups", Stat.STRENGTH, 20, physical=True, step=5),
    Task("squats", "Squats", Stat.STRENGTH, 30, physical=True, step=5),
    Task("walk", "Walk", Stat.VITALITY, 20, "min", physical=True, step=5),
    Task("water", "Water", Stat.VITALITY, 6, "glasses"),
    Task("sleep_on_time", "Sleep on time", Stat.VITALITY),
    Task("reading", "Reading", Stat.INTELLECT, 15, "min", step=5),
    Task("deep_work", "Deep work", Stat.FOCUS, 30, "min", step=5),
    Task("no_phone_first_hour", "No phone in the first hour", Stat.FOCUS),
    Task("meditation", "Meditation", Stat.SPIRIT, 5, "min"),
    Task("journal", "Journal", Stat.SPIRIT),
)
