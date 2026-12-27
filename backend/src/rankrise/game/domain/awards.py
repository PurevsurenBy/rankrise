"""What a day's progress is worth. Numbers are tunable (game design)."""

from collections.abc import Sequence
from dataclasses import dataclass

from rankrise.game.domain.ranks import Rank

TASK_XP = 30
CLEAR_XP = 30
CLEAR_SOURCE = "clear"
CLEAR_STAT = "focus"
PENALTY_SOURCE = "penalty"  # takes XP away
PENALTY_CLEAR_SOURCE = "penalty_clear"
PENALTY_CLEAR_XP = 15  # less than any missed Daily Quest costs
PENALTY_FAIL_XP = 150  # about what a full day earns


@dataclass(frozen=True, slots=True)
class TaskResult:
    """How far a player got with one task of a day. `full` is the amount that completes it."""

    key: str
    stat: str
    done: int
    full: int

    @property
    def complete(self) -> bool:
        return self.done >= self.full


@dataclass(frozen=True, slots=True)
class Award:
    source: str  # a task key, or CLEAR_SOURCE
    xp: int
    stat: str | None = None  # the stat that gains a point


def day_awards(results: Sequence[TaskResult], rank: Rank) -> tuple[Award, ...]:
    """XP in proportion to progress; stat points and the clear bonus only for complete tasks."""
    awards = [
        Award(
            result.key,
            rank.boost(TASK_XP, min(result.done, result.full), result.full),
            result.stat if result.complete else None,
        )
        for result in results
        if result.done > 0
    ]
    if results and all(result.complete for result in results):
        awards.append(Award(CLEAR_SOURCE, rank.boost(CLEAR_XP), CLEAR_STAT))
    return tuple(awards)
