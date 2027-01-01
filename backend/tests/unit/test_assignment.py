from collections.abc import Iterable
from datetime import date, timedelta
from itertools import combinations

import pytest

from rankrise.quests.application.tasks import AssignedTasks
from rankrise.quests.domain.assignment import (
    DayStart,
    assign_tasks,
    available_tasks,
    exclusions_among,
    max_exclusions,
)
from rankrise.quests.domain.catalog import ACTIVE_TASKS, EQUIPMENT, Stat, Task

TODAY, DAY = date(2026, 12, 28), timedelta(days=1)
BASIC = available_tasks(())  # what everybody can get
TARGETS = {task.key: task.target for task in BASIC}
START = DayStart(TARGETS)


def split(tasks: Iterable[Task]) -> tuple[list[Task], list[Task]]:
    """The exercises and the calm tasks."""
    tasks = list(tasks)
    return [t for t in tasks if t.physical], [t for t in tasks if not t.physical]


def stats(tasks: Iterable[Task]) -> set[Stat]:
    return {task.stat for task in tasks}


def test_a_quest_has_a_strength_and_an_endurance_exercise() -> None:
    for equipment in ([], [item.key for item in EQUIPMENT]):
        start = DayStart({task.key: task.target for task in available_tasks(equipment)})
        for user_id in range(1, 200):
            exercises, calm = split(assign_tasks(user_id, TODAY, start, ()))
            assert sorted(task.stat for task in exercises) == [Stat.STRENGTH, Stat.VITALITY]
            assert len(stats(calm)) == 2


def test_sets_differ_between_days_and_players() -> None:
    assert assign_tasks(1, TODAY, START, ()) == assign_tasks(1, TODAY, START, ())
    assert len({assign_tasks(1, TODAY + n * DAY, START, ()) for n in range(20)}) > 10
    assert len({assign_tasks(user_id, TODAY, START, ()) for user_id in range(20)}) > 10


def test_yesterdays_tasks_do_not_return_and_every_task_gets_its_turn() -> None:
    for user_id in range(1, 30):
        seen, yesterday = set(), set[str]()
        for n in range(60):
            tasks = assign_tasks(user_id, TODAY + n * DAY, DayStart(TARGETS, yesterday), ())
            keys = {task.key for task in tasks}
            assert not keys & yesterday
            assert sorted(task.stat for task in split(tasks)[0]) == [Stat.STRENGTH, Stat.VITALITY]
            yesterday = keys
            seen |= keys
        assert seen == set(TARGETS)


def test_yesterdays_task_returns_if_the_limits_leave_nothing_else() -> None:
    others = [task for task in BASIC if task.physical and task.key not in ("walk", "push_ups")]
    start = DayStart(TARGETS, ["walk", "push_ups", "water", "reading"])
    exercises, calm = split(assign_tasks(1, TODAY, start, others))
    assert {task.key for task in exercises} == {"walk", "push_ups"}
    assert not {task.key for task in calm} & {"water", "reading"}


def test_every_allowed_set_of_exclusions_leaves_a_full_and_balanced_quest() -> None:
    for count in range(max_exclusions(BASIC) + 1):
        for excluded in combinations(BASIC, count):
            tasks = assign_tasks(7, TODAY, START, excluded)
            allowed = [task for task in BASIC if task not in excluded]
            assert len(set(tasks)) == 4
            assert not set(tasks) & set(excluded)
            exercises, calm = split(tasks)
            possible_exercises, possible_calm = split(allowed)
            # Two of each, unless there are too few of one kind.
            assert len(exercises) == max(min(2, len(possible_exercises)), 4 - len(possible_calm))
            # As different as possible.
            for chosen, possible in ((exercises, possible_exercises), (calm, possible_calm)):
                assert len(stats(chosen)) == min(len(chosen), len(stats(possible)))


def test_excluding_an_unassigned_task_changes_nothing() -> None:
    for user_id in range(1, 50):
        tasks = assign_tasks(user_id, TODAY, START, ())
        for other in set(BASIC) - set(tasks):
            assert assign_tasks(user_id, TODAY, START, (other,)) == tasks


def test_a_day_is_made_of_the_tasks_and_targets_it_began_with() -> None:
    tasks = assign_tasks(1, TODAY, DayStart({"walk": 10, "water": 6, "a_removed_task": 1}), ())
    assert [(task.key, task.target) for task in tasks] == [
        ("walk", 10),
        ("water", 6),
    ]
    # A task counts as excluded even if its target has changed since.
    [walk] = [task for task in BASIC if task.key == "walk"]
    assert walk.target != 10
    kept = assign_tasks(1, TODAY, DayStart({"walk": 10, "water": 6}), (walk,))
    assert [task.key for task in kept] == ["water"]


def test_equipment_adds_tasks() -> None:
    assert not any(task.equipment for task in BASIC)
    added = set(available_tasks(["pull_up_bar"])) - set(BASIC)
    assert {task.key for task in added} == {"pull_ups", "dead_hang"}
    assert available_tasks([item.key for item in EQUIPMENT]) == ACTIVE_TASKS


def test_without_the_equipment_there_are_still_enough_tasks() -> None:
    everything = available_tasks([item.key for item in EQUIPMENT])
    calm = [task for task in everything if not task.physical]
    bodyweight = [task for task in BASIC if task.physical]
    # Allowed with all the equipment, but without it nothing would be left.
    excluded = {task.key for task in (*calm, *bodyweight)}
    assert len(excluded) == len(BASIC) <= max_exclusions(everything)
    assert exclusions_among(everything, excluded) == BASIC
    assert exclusions_among(BASIC, excluded) == tuple(bodyweight)
    # While there is room, other tasks count too.
    assert {task.key for task in exclusions_among(BASIC, {"walk", "water"})} == {"walk", "water"}


async def test_too_many_exclusions_are_refused() -> None:
    class Nothing:
        async def load(self, user_id: int, day: date | None = None) -> None:
            return None

        async def save(self, user_id: int, task_keys: object) -> None:
            raise NotImplementedError

        async def begin(self, user_id: int, day: date, start: object) -> DayStart:
            raise NotImplementedError

        async def rank_index(self, user_id: int, day: date) -> int:
            raise NotImplementedError

    with pytest.raises(ValueError, match="at most 8"):
        await AssignedTasks(Nothing(), Nothing(), Nothing(), Nothing(), Nothing()).exclude(
            1, BASIC[:9]
        )
