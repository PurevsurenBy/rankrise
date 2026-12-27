"""Ranks follow the level, and a higher one earns more XP. Numbers are tunable (game design)."""

from dataclasses import dataclass

BONUS_PER_RANK = 25  # percent


@dataclass(frozen=True, slots=True)
class Rank:
    name: str
    from_level: int
    bonus: int  # percent on top of all XP earned

    def boost(self, xp: int, share: int = 1, whole: int = 1) -> int:
        """This share of the XP, with the bonus. Rounded down only once, at the end."""
        return xp * share * (100 + self.bonus) // (whole * 100)


RANKS = tuple(
    Rank(name, from_level, BONUS_PER_RANK * index)
    for index, (name, from_level) in enumerate(
        [("E", 1), ("D", 6), ("C", 15), ("B", 30), ("A", 50), ("S", 70)]
    )
)


def rank_at(level: int) -> Rank:
    return [rank for rank in RANKS if rank.from_level <= level][-1]


def rank_after(rank: Rank) -> Rank | None:
    """The next rank, or None after the highest."""
    return next((higher for higher in RANKS if higher.from_level > rank.from_level), None)
