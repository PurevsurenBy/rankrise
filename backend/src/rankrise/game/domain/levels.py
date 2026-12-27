"""The level curve. Numbers are tunable (game design)."""

import math
from dataclasses import dataclass

from rankrise.game.domain.ranks import Rank, rank_at


def xp_to_next(level: int) -> int:
    """XP between a level and the one after it, rounded to the nearest 10."""
    return round(5 * math.pow(level, 1.2)) * 10


@dataclass(frozen=True, slots=True)
class Level:
    number: int
    xp: int  # earned within this level
    xp_to_next: int  # what the whole level takes

    @property
    def rank(self) -> Rank:
        return rank_at(self.number)


def level_at(total_xp: int) -> Level:
    number, xp = 1, total_xp
    while xp >= (needed := xp_to_next(number)):
        xp -= needed
        number += 1
    return Level(number, xp, needed)


PENALTY_SHARE = 0.5


def penalty_xp(total_xp: int) -> int:
    """What a failed Penalty Quest takes: a share of the current level, never the level itself."""
    return int(level_at(total_xp).xp * PENALTY_SHARE)
