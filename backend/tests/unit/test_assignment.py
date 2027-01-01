from collections.abc import Iterable
from datetime import date, timedelta
from itertools import combinations

import pytest

from rankrise.quests.application.tasks import AssignedTasks
from rankrise.quests.domain.assignment import (
    assign_tasks,
    available_tasks,
    exclusions_among,
    max_exclusions,
    week_start,
)
from rankrise.quests.domain.catalog import ACTIVE_TASKS, EQUIPMENT, Stat, Task

MONDAY = date(2026, 12, 28)  # its week runs into the new year
BASIC = available_tasks(())  # what everybody can get
TARGETS = {task.key: task.target for task in BASIC}


def split(tasks: Iterable[Task]) -> tuple[list[Task], list[Task]]:
    """The exercises and the calm tasks."""
    tasks = list(tasks)
    return [t for t in tasks if t.physical], [t for t in tasks if not t.physical]


def stats(tasks: Iterable[Task]) -> set[Stat]:
    return {task.stat for task in tasks}


def test_a_quest_has_a_strength_and_an_endurance_exercise() -> None:
    for equipment in ([], [item.key for item in EQUIPMENT]):
        targets = {task.key: task.target for task in available_tasks(equipment)}
        for user_id in range(1, 200):
            exercises, calm = split(assign_tasks(user_id, MONDAY, targets, ()))
            assert sorted(task.stat for task in exercises) == [Stat.STRENGTH, Stat.VITALITY]
            assert len(stats(calm)) == 2


def test_the_set_lasts_from_monday_to_sunday() -> None:
    for user_id in range(1, 50):
        week = {assign_tasks(user_id, MONDAY + timedelta(days=n), TARGETS, ()) for n in range(7)}
        assert len(week) == 1


def test_sets_differ_between_weeks_and_players() -> None:
    assert len({assign_tasks(1, MONDAY + timedelta(weeks=n), TARGETS, ()) for n in range(20)}) > 10
    assert len({assign_tasks(user_id, MONDAY, TARGETS, ()) for user_id in range(20)}) > 10


def test_every_allowed_set_of_exclusions_leaves_a_full_and_balanced_quest() -> None:
    for count in range(max_exclusions(BASIC) + 1):
        for excluded in combinations(BASIC, count):
            tasks = assign_tasks(7, MONDAY, TARGETS, excluded)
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


def test_every_task_gets_its_turn() -> None:
    seen = {
        task
        for n in range(30)
        for task in assign_tasks(1, MONDAY + timedelta(weeks=n), TARGETS, ())
    }
    assert seen == set(BASIC)


def test_excluding_an_unassigned_task_changes_nothing() -> None:
    for user_id in range(1, 50):
        tasks = assign_tasks(user_id, MONDAY, TARGETS, ())
        for other in set(BASIC) - set(tasks):
            assert assign_tasks(user_id, MONDAY, TARGETS, (other,)) == tasks


def test_a_week_is_made_of_the_tasks_and_targets_it_began_with() -> None:
    tasks = assign_tasks(1, MONDAY, {"walk": 10, "water": 6, "a_removed_task": 1}, ())
    assert [(task.key, task.target) for task in tasks] == [
        ("walk", 10),
        ("water", 6),
    ]
    # A task counts as excluded even if its target has changed since.
    [walk] = [task for task in BASIC if task.key == "walk"]
    assert walk.target != 10
    kept = assign_tasks(1, MONDAY, {"walk": 10, "water": 6}, (walk,))
    assert [task.key for task in kept] == ["water"]


def test_a_week_starts_on_monday() -> None:
    assert {week_start(MONDAY + timedelta(days=n)) for n in range(7)} == {MONDAY}
    assert week_start(MONDAY + timedelta(days=7)) == MONDAY + timedelta(days=7)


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
        async def load(self, user_id: int, monday: date | None = None) -> None:
            return None

        async def save(self, user_id: int, task_keys: object) -> None:
            raise NotImplementedError

        async def begin(self, user_id: int, monday: date, targets: object) -> dict[str, int]:
            raise NotImplementedError

        async def rank_index(self, user_id: int, day: date) -> int:
            raise NotImplementedError

    with pytest.raises(ValueError, match="at most 8"):
        await AssignedTasks(Nothing(), Nothing(), Nothing(), Nothing(), Nothing()).exclude(
            1, BASIC[:9]
        )
