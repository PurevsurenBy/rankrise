from datetime import date, timedelta

import pytest

from rankrise.game.domain.awards import CLEAR_SOURCE, CLEAR_STAT, Award, TaskResult, day_awards
from rankrise.game.domain.levels import Level, level_at, xp_to_next
from rankrise.game.domain.streaks import streak
from rankrise.quests.domain.catalog import CATALOG, Stat


@pytest.mark.parametrize(
    ("level", "to_next", "floor"),
    [
        (1, 50, 0),
        (2, 110, 50),
        (3, 190, 160),
        (5, 340, 610),
        (10, 790, 3210),
        (20, 1820, 15650),
        (35, 3560, 54910),
        (50, 5470, 121530),
        (70, 8190, 256410),
    ],
)
def test_level_curve_matches_the_design_table(level: int, to_next: int, floor: int) -> None:
    assert xp_to_next(level) == to_next
    assert level_at(floor) == Level(level, 0, to_next)
    if floor:
        assert level_at(floor - 1).number == level - 1


def test_partial_progress_earns_a_share_but_no_stat() -> None:
    assert day_awards([TaskResult("push_ups", "strength", 15, 20)]) == (Award("push_ups", 22),)
    assert day_awards([TaskResult("push_ups", "strength", 0, 20)]) == ()
    assert day_awards([]) == ()


def test_a_full_clear_earns_the_bonus() -> None:
    walk = TaskResult("walk", "vitality", 20, 20)
    journal = TaskResult("journal", "spirit", 1, 1)
    assert day_awards([walk, journal]) == (
        Award("walk", 30, "vitality"),
        Award("journal", 30, "spirit"),
        Award(CLEAR_SOURCE, 30, CLEAR_STAT),
    )
    unfinished = TaskResult("journal", "spirit", 0, 1)
    assert day_awards([walk, unfinished]) == (Award("walk", 30, "vitality"),)


def test_awards_fit_the_quest_catalog() -> None:
    """The two contexts share these names as plain text."""
    assert CLEAR_STAT in set(Stat)
    assert CLEAR_SOURCE not in {task.key for task in CATALOG}


@pytest.mark.parametrize(
    ("cleared_days_ago", "expected"),
    [
        ([], 0),
        ([0], 1),
        ([1], 1),  # today is not over
        ([0, 1, 2], 3),
        ([1, 2], 2),
        ([2, 3], 0),  # yesterday was missed
        ([0, 2, 3], 1),
        ([-1, 0], 1),  # a day ahead, left by moving to a timezone further west
    ],
)
def test_streak_counts_consecutive_clears(cleared_days_ago: list[int], expected: int) -> None:
    today = date(2027, 1, 1)
    assert (
        streak({today - timedelta(days=ago) for ago in cleared_days_ago}, set(), today) == expected
    )
