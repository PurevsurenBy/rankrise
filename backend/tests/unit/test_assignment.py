from datetime import date, timedelta
from itertools import combinations

import pytest

from rankrise.quests.application.tasks import AssignedTasks
from rankrise.quests.domain.assignment import MAX_EXCLUSIONS, assign_tasks
from rankrise.quests.domain.catalog import CATALOG

MONDAY = date(2026, 12, 28)  # its week runs into the new year


def test_the_set_lasts_from_monday_to_sunday() -> None:
    for user_id in range(1, 50):
        week = {assign_tasks(user_id, MONDAY + timedelta(days=n), ()) for n in range(7)}
        assert len(week) == 1


def test_sets_differ_between_weeks_and_players() -> None:
    assert len({assign_tasks(1, MONDAY + timedelta(weeks=n), ()) for n in range(20)}) > 10
    assert len({assign_tasks(user_id, MONDAY, ()) for user_id in range(20)}) > 10


def test_every_allowed_set_of_exclusions_leaves_a_full_and_balanced_quest() -> None:
    for count in range(MAX_EXCLUSIONS + 1):
        for excluded in combinations(CATALOG, count):
            tasks = assign_tasks(7, MONDAY, excluded)
            allowed = [task for task in CATALOG if task not in excluded]
            assert len(set(tasks)) == 4
            assert not set(tasks) & set(excluded)
            assert any(t.physical for t in tasks) == any(t.physical for t in allowed)
            assert len({t.stat for t in tasks}) == min(4, len({t.stat for t in allowed}))


def test_every_task_gets_its_turn() -> None:
    seen = {task for n in range(30) for task in assign_tasks(1, MONDAY + timedelta(weeks=n), ())}
    assert seen == set(CATALOG)


def test_excluding_an_unassigned_task_changes_nothing() -> None:
    for user_id in range(1, 50):
        tasks = assign_tasks(user_id, MONDAY, ())
        for other in set(CATALOG) - set(tasks):
            assert assign_tasks(user_id, MONDAY, (other,)) == tasks


async def test_too_many_exclusions_are_refused() -> None:
    class Unused:
        async def load(self, user_id: int) -> None:
            raise NotImplementedError

        async def save(self, user_id: int, task_keys: object) -> None:
            raise NotImplementedError

        async def rank_index(self, user_id: int, day: date) -> int:
            raise NotImplementedError

    with pytest.raises(ValueError, match="at most 4"):
        await AssignedTasks(Unused(), Unused()).exclude(1, CATALOG[:5])
