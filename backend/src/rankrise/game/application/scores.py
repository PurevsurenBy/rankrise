from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from rankrise.game.domain.awards import Award, TaskResult, day_awards
from rankrise.game.domain.levels import Level, level_at


class AwardRepository(Protocol):
    async def replace_day(
        self, user_id: int, day: date, awards: Sequence[Award]
    ) -> tuple[int, int]:
        """Replace all awards of a day. Returns the player's total XP before and after."""
        ...

    async def total_xp(self, user_id: int) -> int: ...

    async def stats(self, user_id: int) -> Mapping[str, int]:
        """Points per stat; stats without points may be missing."""
        ...


@dataclass(frozen=True, slots=True)
class Settlement:
    """Where a player stands once a day's awards are up to date."""

    xp_today: int
    level: Level
    leveled_up: bool


@dataclass(frozen=True, slots=True)
class Profile:
    level: Level
    total_xp: int
    stats: Mapping[str, int]


class Scores:
    def __init__(self, repository: AwardRepository) -> None:
        self._repository = repository

    async def settle(self, user_id: int, day: date, results: Sequence[TaskResult]) -> Settlement:
        """Make a day's awards match its progress. Safe to repeat, and corrections count too."""
        awards = day_awards(results)
        before, after = await self._repository.replace_day(user_id, day, awards)
        level = level_at(after)
        return Settlement(
            xp_today=sum(award.xp for award in awards),
            level=level,
            leveled_up=level.number > level_at(before).number,
        )

    async def profile(self, user_id: int) -> Profile:
        total_xp = await self._repository.total_xp(user_id)
        return Profile(level_at(total_xp), total_xp, await self._repository.stats(user_id))
