import pytest

from rankrise.quests.domain.catalog import CATALOG
from rankrise.quests.domain.progress import TaskProgress

TASKS = {task.key: task for task in CATALOG}


@pytest.mark.parametrize(
    ("key", "targets"),
    [
        ("push_ups", [20, 25, 25, 30, 30, 35]),
        ("squats", [30, 35, 40, 45, 50, 55]),
        ("walk", [20, 25, 25, 30, 30, 35]),
        ("water", [6, 7, 8, 9, 10, 10]),  # the last one would be 11
        ("sleep_on_time", [None] * 6),
        ("reading", [15, 15, 20, 20, 25, 25]),
        ("deep_work", [30, 35, 40, 45, 50, 55]),
        ("no_phone_first_hour", [None] * 6),
        ("meditation", [5, 6, 7, 7, 8, 9]),
        ("journal", [None] * 6),
    ],
)
def test_targets_grow_with_the_rank(key: str, targets: list[int | None]) -> None:
    assert [TASKS[key].at_rank(rank).target for rank in range(6)] == targets
    assert TASKS[key].at_rank(0) == TASKS[key]


def test_every_task_offers_a_short_list_from_nothing_to_its_target() -> None:
    for task in CATALOG:
        choices = TaskProgress(task).choices
        assert choices[0] == 0
        assert choices[-1] == (task.target or 1)
        assert len(set(choices)) == len(choices) <= 8
    assert TaskProgress(TASKS["reading"]).choices == (0, 5, 10, 15)
    assert TaskProgress(TASKS["journal"]).choices == (0, 1)


def test_summary_shows_partial_progress() -> None:
    walk, push_ups = TASKS["walk"], TASKS["push_ups"]
    assert TaskProgress(walk).summary == "Walk · 20 min"
    assert TaskProgress(walk, 5).summary == "Walk · 5 of 20 min"
    assert TaskProgress(walk, 20).summary == "Walk · 20 min"
    assert TaskProgress(push_ups, 15).summary == "Push-ups · 15 of 20"
    assert TaskProgress(TASKS["journal"], 1).summary == "Journal"


def test_a_task_is_complete_at_its_target() -> None:
    assert not TaskProgress(TASKS["walk"], 15).complete
    assert TaskProgress(TASKS["walk"], 20).complete
    assert not TaskProgress(TASKS["journal"]).complete
    assert TaskProgress(TASKS["journal"], 1).complete
