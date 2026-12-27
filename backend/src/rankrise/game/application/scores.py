from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Protocol

from rankrise.game.application.rest import RestRepository
from rankrise.game.domain.awards import (
    PENALTY_CLEAR_SOURCE,
    PENALTY_CLEAR_XP,
    PENALTY_FAIL_XP,
    Award,
    TaskResult,
    day_awards,
)
from rankrise.game.domain.levels import Level, level_at
from rankrise.game.domain.ranks import RANKS, Rank
from rankrise.game.domain.streaks import streak

DAY = timedelta(days=1)


class AwardRepository(Protocol):
    async def replace_day(
        self, user_id: int, day: date, awards: Sequence[Award], *, penalty: bool = False
    ) -> tuple[int, int]:
        """Replace what a day's Daily Quest earned, or its Penalty Quest.

        Returns the player's total XP before and after.
        """
        ...

    async def xp_earned(self, user_id: int, day: date) -> int:
        """What the day earned, without XP taken away."""
        ...

    async def total_xp(self, user_id: int, through: date | None = None) -> int:
        """All XP, or only that of the days up to and including this one."""
        ...

    async def take_xp(self, user_id: int, day: date, xp: int) -> None:
        """Take XP for the Penalty Quest failed on this day. Only the first time counts."""
        ...

    async def xp_taken(self, user_id: int, day: date) -> int: ...

    async def stats(self, user_id: int) -> Mapping[str, int]:
        """Points per stat; stats without points may be missing."""
        ...

    async def cleared_days(self, user_id: int) -> Collection[date]:
        """The days with a full clear."""
        ...


@dataclass(frozen=True, slots=True)
class Reached:
    """A new level, and the new rank if it brought one."""

    level: int
    rank: Rank | None


def _reached(before: int, after: int) -> Reached | None:
    """What the step between two XP totals brought."""
    old, new = level_at(before), level_at(after)
    if new.number <= old.number:
        return None
    return Reached(new.number, new.rank if new.rank != old.rank else None)


@dataclass(frozen=True, slots=True)
class Lost:
    """What a failed Penalty Quest took, and the lower level and rank if it cost them."""

    xp: int
    level: int | None
    rank: Rank | None


@dataclass(frozen=True, slots=True)
class Settlement:
    """Where a player stands once a day's awards are up to date."""

    xp_today: int
    level: Level
    reached: Reached | None
    streak: int
    covered: bool  # today, by a rest shield or sick mode
    paused: bool  # covered and not cleared
    lost: Lost | None  # for a Penalty Quest failed yesterday


@dataclass(frozen=True, slots=True)
class Profile:
    level: Level
    total_xp: int
    stats: Mapping[str, int]
    streak: int
    covered: bool
    paused: bool
    lost: Lost | None
    penalty_clear_xp: int  # what clearing today's Penalty Quest earns
    penalty_fail_xp: int  # and what failing it takes, as far as the player has that much


class Scores:
    def __init__(self, repository: AwardRepository, rest: RestRepository) -> None:
        self._repository = repository
        self._rest = rest

    async def settle(self, user_id: int, today: date, results: Sequence[TaskResult]) -> Settlement:
        """Make today's awards match its progress. Safe to repeat, and corrections count too."""
        awards = day_awards(results, await self._rank_for(user_id, today))
        before, after = await self._repository.replace_day(user_id, today, awards)
        length, covered, paused = await self._streak(user_id, today)
        return Settlement(
            xp_today=await self._repository.xp_earned(user_id, today),
            level=level_at(after),
            reached=_reached(before, after),
            streak=length,
            covered=covered,
            paused=paused,
            lost=await self._lost(user_id, today - DAY),
        )

    async def settle_penalty(self, user_id: int, today: date, *, cleared: bool) -> Reached | None:
        """Make the XP for today's Penalty Quest match its progress."""
        xp = (await self._rank_for(user_id, today)).boost(PENALTY_CLEAR_XP)
        awards = [Award(PENALTY_CLEAR_SOURCE, xp)] if cleared else []
        before, after = await self._repository.replace_day(user_id, today, awards, penalty=True)
        return _reached(before, after)

    async def profile(self, user_id: int, today: date) -> Profile:
        total_xp = await self._repository.total_xp(user_id)
        length, covered, paused = await self._streak(user_id, today)
        rank = await self._rank_for(user_id, today)
        return Profile(
            level=level_at(total_xp),
            total_xp=total_xp,
            stats=await self._repository.stats(user_id),
            streak=length,
            covered=covered,
            paused=paused,
            lost=await self._lost(user_id, today - DAY),
            penalty_clear_xp=rank.boost(PENALTY_CLEAR_XP),
            penalty_fail_xp=rank.boost(PENALTY_FAIL_XP),
        )

    async def rank_index(self, user_id: int, day: date) -> int:
        """The rank that counts on a day, from 0 for the lowest."""
        return RANKS.index(await self._rank_for(user_id, day))

    async def is_cleared(self, user_id: int, day: date) -> bool:
        return day in await self._repository.cleared_days(user_id)

    async def is_covered(self, user_id: int, day: date) -> bool:
        return day in await self._rest.covered_days(user_id)

    async def is_active(self, user_id: int, day: date) -> bool:
        """Whether the day earned any XP."""
        return await self._repository.xp_earned(user_id, day) > 0

    async def take_penalty_xp(self, user_id: int, day: date) -> None:
        """For a Penalty Quest that was not cleared by the end of this day.

        This can cost the player their level and rank, but never more XP than they have.
        """
        xp = (await self._rank_for(user_id, day)).boost(PENALTY_FAIL_XP)
        total_xp = await self._repository.total_xp(user_id, through=day)
        await self._repository.take_xp(user_id, day, min(xp, total_xp))

    async def _rank_for(self, user_id: int, day: date) -> Rank:
        """The rank that counts on a day: the one the player started it with.

        A day's XP is calculated anew with every tap, so a promotion during the day must not
        change what was already earned, or the targets of a quest already begun.
        """
        return level_at(await self._repository.total_xp(user_id, through=day - DAY)).rank

    async def _lost(self, user_id: int, day: date) -> Lost | None:
        xp = await self._repository.xp_taken(user_id, day)
        if not xp:
            return None
        left = await self._repository.total_xp(user_id, through=day)
        old, new = level_at(left + xp), level_at(left)
        return Lost(
            xp,
            new.number if new.number != old.number else None,
            new.rank if new.rank != old.rank else None,
        )

    async def _streak(self, user_id: int, today: date) -> tuple[int, bool, bool]:
        """The streak, and whether today is covered and whether that pauses it."""
        cleared = await self._repository.cleared_days(user_id)
        covered = await self._rest.covered_days(user_id)
        paused = today in covered and today not in cleared
        return streak(cleared, covered, today), today in covered, paused
