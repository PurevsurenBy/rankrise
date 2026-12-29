from rankrise.quests.domain.assignment import MAX_EXCLUSIONS
from rankrise.quests.domain.catalog import ACTIVE_TASKS, CATALOG
from rankrise.quests.domain.penalty import Penalty, pick_penalty

TASKS = {task.key: task for task in CATALOG}


def test_the_easiest_assigned_task_is_picked() -> None:
    assigned = [TASKS[key] for key in ("walk", "reading", "deep_work", "water")]
    assert pick_penalty(assigned, ()) == Penalty("reading", 15)
    assert pick_penalty([TASKS["squats"], *assigned], ()) == Penalty("squats", 30)
    assert pick_penalty([TASKS["plank"], TASKS["push_ups"]], ()) == Penalty("plank", 30)


def test_there_is_always_a_task_to_pick() -> None:
    assert len([task for task in ACTIVE_TASKS if task.penalty is not None]) > MAX_EXCLUSIONS
    # Water makes no sense twice a day, so the penalty comes from what is not excluded.
    excluded = [task for task in ACTIVE_TASKS if task.physical]
    assert pick_penalty([TASKS["water"]], excluded) == Penalty("breathing", 5)


def test_a_penalty_keeps_its_own_target() -> None:
    progress = Penalty("push_ups", 25, 10).progress
    assert progress.summary == "Push-ups · 10 of 25"
    assert progress.choices[-1] == 25
