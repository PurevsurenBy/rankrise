"""The tasks a Daily Quest can be made of. They are listed in quests/tasks.toml."""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from importlib import resources
from typing import Any

GROWTH_PER_RANK = 15  # percent of the base target


class Stat(StrEnum):
    STRENGTH = "strength"
    VITALITY = "vitality"
    INTELLECT = "intellect"
    FOCUS = "focus"
    SPIRIT = "spirit"


@dataclass(frozen=True, slots=True, kw_only=True)
class Task:
    """tasks.toml explains each field."""

    key: str
    id: int
    name: str
    stat: Stat
    target: int | None = None  # at the lowest rank; None for tasks that are simply done or not
    unit: str = ""
    step: int = 1
    ceiling: int | None = None
    physical: bool = False
    penalty: int | None = None
    retired: bool = False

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


_FIELD_TYPES = {
    "id": int,
    "name": str,
    "stat": str,
    "target": int,
    "unit": str,
    "step": int,
    "ceiling": int,
    "physical": bool,
    "penalty": int,
    "retired": bool,
}


def _parse_task(key: str, fields: Mapping[str, Any]) -> Task:
    for name, value in fields.items():
        if name not in _FIELD_TYPES:
            raise ValueError(f"unknown field {name}")
        if type(value) is not _FIELD_TYPES[name]:
            raise ValueError(f"{name} must be of type {_FIELD_TYPES[name].__name__}")
    if missing := {"id", "name", "stat"} - fields.keys():
        raise ValueError(f"missing {', '.join(sorted(missing))}")
    task = Task(key=key, **{**fields, "stat": Stat(fields["stat"])})
    if task.id < 0 or task.step < 1:
        raise ValueError("id must be at least 0, and step at least 1")
    for amount in (task.target, task.ceiling):
        if amount is not None and (amount < 1 or amount % task.step):
            raise ValueError("target and ceiling must be multiples of step")
    if task.ceiling is not None and task.ceiling < (task.target or 0):
        raise ValueError("ceiling must not be below target")
    if task.penalty is not None and task.target is None:
        raise ValueError("a penalty needs a target")
    return task


def parse_catalog(text: str) -> tuple[Task, ...]:
    """Read tasks from TOML. Raises ValueError if anything in it is wrong."""
    tasks = []
    for key, fields in tomllib.loads(text).items():
        try:
            tasks.append(_parse_task(key, fields))
        except ValueError as error:
            raise ValueError(f"task {key}: {error}") from error
    if len({task.id for task in tasks}) < len(tasks):
        raise ValueError("two tasks have the same id")
    return tuple(tasks)


# Every task there ever was, because old records refer to them.
CATALOG = parse_catalog(
    resources.files("rankrise.quests").joinpath("tasks.toml").read_text(encoding="utf-8")
)
# Those the System still gives out.
ACTIVE_TASKS = tuple(task for task in CATALOG if not task.retired)
