from datetime import date, timedelta

import pytest

from rankrise.game.domain.awards import CLEAR_SOURCE, CLEAR_STAT, Award, TaskResult, day_awards
from rankrise.game.domain.levels import Level, level_at, xp_to_next
from rankrise.game.domain.ranks import RANKS, rank_after, rank_at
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


E, D, *_, S = RANKS


def test_ranks_follow_the_level() -> None:
    first_levels = {rank.name: rank.from_level for rank in RANKS}
    assert first_levels == {"E": 1, "D": 6, "C": 15, "B": 30, "A": 50, "S": 70}
    assert [rank_at(level).name for level in (1, 5, 6, 14, 15, 69, 70, 200)] == list("EEDDCASS")
    assert [rank.bonus for rank in RANKS] == [0, 25, 50, 75, 100, 125]
    assert rank_after(E) == D
    assert rank_after(S) is None


def test_a_rank_raises_every_award_and_rounds_down_once() -> None:
    push_ups = TaskResult("push_ups", "strength", 15, 25)
    walk = TaskResult("walk", "vitality", 20, 20)
    assert [award.xp for award in day_awards([push_ups, walk], D)] == [22, 37]
    # 30 x 1/4 x 1.75 is 13.125. Rounding the 7.5 down before the bonus would give 12.
    assert day_awards([TaskResult("walk", "vitality", 5, 20)], rank_at(30))[0].xp == 13
    assert [award.xp for award in day_awards([walk], S)] == [67, 67]


def test_partial_progress_earns_a_share_but_no_stat() -> None:
    assert day_awards([TaskResult("push_ups", "strength", 15, 20)], E) == (Award("push_ups", 22),)
    assert day_awards([TaskResult("push_ups", "strength", 0, 20)], E) == ()
    assert day_awards([], E) == ()


def test_a_full_clear_earns_the_bonus() -> None:
    walk = TaskResult("walk", "vitality", 20, 20)
    meditation = TaskResult("meditation", "spirit", 1, 1)
    assert day_awards([walk, meditation], E) == (
        Award("walk", 30, "vitality"),
        Award("meditation", 30, "spirit"),
        Award(CLEAR_SOURCE, 30, CLEAR_STAT),
    )
    unfinished = TaskResult("meditation", "spirit", 0, 1)
    assert day_awards([walk, unfinished], E) == (Award("walk", 30, "vitality"),)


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
