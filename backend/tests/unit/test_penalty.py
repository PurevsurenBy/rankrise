import pytest

from rankrise.game.domain.levels import level_at, penalty_xp
from rankrise.quests.domain.assignment import MAX_EXCLUSIONS
from rankrise.quests.domain.catalog import CATALOG
from rankrise.quests.domain.penalty import PENALTY_ORDER, Penalty, pick_penalty

TASKS = {task.key: task for task in CATALOG}


def test_the_easiest_assigned_task_is_picked() -> None:
    assigned = [TASKS[key] for key in ("walk", "reading", "deep_work", "journal")]
    assert pick_penalty(assigned, ()) == Penalty("reading", 15)
    assert pick_penalty([TASKS["squats"], *assigned], ()) == Penalty("squats", 30)


def test_there_is_always_a_task_to_pick() -> None:
    assert {TASKS[key].target is not None for key in PENALTY_ORDER} == {True}
    assert len(PENALTY_ORDER) > MAX_EXCLUSIONS
    # None of these makes sense twice a day, so the penalty comes from what is not excluded.
    assigned = [TASKS[key] for key in ("water", "sleep_on_time", "no_phone_first_hour", "journal")]
    excluded = [TASKS[key] for key in ("push_ups", "squats", "walk", "reading")]
    assert pick_penalty(assigned, excluded) == Penalty("meditation", 5)


def test_a_penalty_keeps_its_own_target() -> None:
    progress = Penalty("push_ups", 25, 10).progress
    assert progress.summary == "Push-ups · 10 of 25"
    assert progress.choices[-1] == 25


@pytest.mark.parametrize(("total", "taken"), [(0, 0), (49, 24), (50, 0), (5490, 300)])
def test_a_failed_penalty_takes_half_of_the_current_level(total: int, taken: int) -> None:
    assert penalty_xp(total) == taken
    assert level_at(total - taken).number == level_at(total).number
