"""The tasks a Daily Quest can be made of. They are listed in quests/tasks.toml."""

import tomllib
from collections.abc import Callable, Mapping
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
class Equipment:
    """Something a player may have at home, which some tasks need."""

    key: str
    id: int
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Task:
    """tasks.toml explains each field."""

    key: str
    id: int
    name: str
    stat: Stat
    target: int  # at the lowest rank
    unit: str = ""
    step: int = 1
    ceiling: int | None = None
    physical: bool = False
    equipment: str | None = None  # its key
    penalty: int | None = None
    retired: bool = False

    @property
    def goal(self) -> str:
        """Name and target, e.g. "Walk · 20 min"."""
        return f"{self.name} · {self.target} {self.unit}".rstrip()

    def at_rank(self, rank: int) -> Task:
        """The task with the target of a rank, counted from 0."""
        return self.scaled(100 + GROWTH_PER_RANK * rank)

    def scaled(self, percent: int) -> Task:
        """The task with this percentage of its target, rounded to the nearest step."""
        scaled = self.target * percent
        steps = (2 * scaled + 100 * self.step) // (200 * self.step)  # halves round up
        target = max(steps, 1) * self.step
        return replace(self, target=target if self.ceiling is None else min(target, self.ceiling))


_EQUIPMENT_FIELDS = {"id": int, "name": str}
_TASK_FIELDS = {
    "id": int,
    "name": str,
    "stat": str,
    "target": int,
    "unit": str,
    "step": int,
    "ceiling": int,
    "physical": bool,
    "equipment": str,
    "penalty": int,
    "retired": bool,
}


def _check(fields: Mapping[str, Any], types: Mapping[str, type], required: set[str]) -> None:
    for name, value in fields.items():
        if name not in types:
            raise ValueError(f"unknown field {name}")
        if type(value) is not types[name]:
            raise ValueError(f"{name} must be of type {types[name].__name__}")
    if missing := required - fields.keys():
        raise ValueError(f"missing {', '.join(sorted(missing))}")


def _parse_equipment(key: str, fields: Mapping[str, Any]) -> Equipment:
    _check(fields, _EQUIPMENT_FIELDS, {"id", "name"})
    if fields["id"] < 0:
        raise ValueError("id must be at least 0")
    return Equipment(key=key, **fields)


def _parse_task(key: str, fields: Mapping[str, Any]) -> Task:
    _check(fields, _TASK_FIELDS, {"id", "name", "stat", "target"})
    task = Task(key=key, **{**fields, "stat": Stat(fields["stat"])})
    if task.id < 0 or task.step < 1:
        raise ValueError("id must be at least 0, and step at least 1")
    if task.target < 1 or task.target % task.step or (task.ceiling or 0) % task.step:
        raise ValueError("target and ceiling must be multiples of step")
    if task.ceiling is not None and task.ceiling < task.target:
        raise ValueError("ceiling must not be below target")
    return task


def _parse_all[T: (Equipment, Task)](
    kind: str, tables: Mapping[str, Mapping[str, Any]], parse: Callable[[str, Mapping[str, Any]], T]
) -> tuple[T, ...]:
    parsed = []
    for key, fields in tables.items():
        try:
            parsed.append(parse(key, fields))
        except ValueError as error:
            raise ValueError(f"{kind} {key}: {error}") from error
    if len({item.id for item in parsed}) < len(parsed):
        raise ValueError(f"{kind}: the same id is used twice")
    return tuple(parsed)


def parse_catalog(text: str) -> tuple[tuple[Task, ...], tuple[Equipment, ...]]:
    """Read tasks and equipment from TOML. Raises ValueError if anything in it is wrong."""
    tables = tomllib.loads(text)
    equipment = _parse_all("equipment", tables.pop("equipment", {}), _parse_equipment)
    tasks = _parse_all("task", tables, _parse_task)
    known = {item.key for item in equipment}
    for task in tasks:
        if task.equipment is not None and task.equipment not in known:
            raise ValueError(f"task {task.key}: unknown equipment {task.equipment}")
    return tasks, equipment


# Every task there ever was, because old records refer to them.
CATALOG, EQUIPMENT = parse_catalog(
    resources.files("rankrise.quests").joinpath("tasks.toml").read_text(encoding="utf-8")
)
# Those the System still gives out.
ACTIVE_TASKS = tuple(task for task in CATALOG if not task.retired)
