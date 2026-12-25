from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from rankrise.game.domain.awards import Award, TaskResult, day_awards
from rankrise.game.domain.levels import Level, level_at
from rankrise.game.domain.streaks import streak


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

    async def cleared_days(self, user_id: int) -> Collection[date]:
        """The days with a full clear."""
        ...


@dataclass(frozen=True, slots=True)
class Settlement:
    """Where a player stands once a day's awards are up to date."""

    xp_today: int
    level: Level
    leveled_up: bool
    streak: int


@dataclass(frozen=True, slots=True)
class Profile:
    level: Level
    total_xp: int
    stats: Mapping[str, int]
    streak: int


class Scores:
    def __init__(self, repository: AwardRepository) -> None:
        self._repository = repository

    async def settle(self, user_id: int, today: date, results: Sequence[TaskResult]) -> Settlement:
        """Make today's awards match its progress. Safe to repeat, and corrections count too."""
        awards = day_awards(results)
        before, after = await self._repository.replace_day(user_id, today, awards)
        level = level_at(after)
        return Settlement(
            xp_today=sum(award.xp for award in awards),
            level=level,
            leveled_up=level.number > level_at(before).number,
            streak=streak(await self._repository.cleared_days(user_id), today),
        )

    async def profile(self, user_id: int, today: date) -> Profile:
        total_xp = await self._repository.total_xp(user_id)
        return Profile(
            level=level_at(total_xp),
            total_xp=total_xp,
            stats=await self._repository.stats(user_id),
            streak=streak(await self._repository.cleared_days(user_id), today),
        )
