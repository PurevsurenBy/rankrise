from dataclasses import replace
from datetime import date, timedelta
from typing import Protocol

from rankrise.quests.application.tasks import AssignedTasks, Ranks
from rankrise.quests.domain.penalty import ClosedDays, Penalty, pick_penalty
from rankrise.quests.domain.progress import TaskProgress

DAY = timedelta(days=1)


class PenaltyRepository(Protocol):
    async def load(self, user_id: int, day: date) -> Penalty | None:
        """The Penalty Quest due by the end of this day."""
        ...

    async def issue(self, user_id: int, day: date, penalty: Penalty) -> None:
        """Do nothing if the day has one already."""
        ...

    async def replace(self, user_id: int, day: date, penalty: Penalty) -> None: ...

    async def closed(self, user_id: int) -> ClosedDays | None:
        """None if no day was closed yet."""
        ...

    async def close(self, user_id: int, closed: ClosedDays) -> None: ...


class DayRecords(Ranks, Protocol):
    """What the game context knows about a player's days."""

    async def is_cleared(self, user_id: int, day: date) -> bool: ...

    async def is_covered(self, user_id: int, day: date) -> bool: ...

    async def is_active(self, user_id: int, day: date) -> bool:
        """Whether the player recorded any progress."""
        ...

    async def take_penalty_xp(self, user_id: int, day: date) -> None:
        """Take XP for a failed Penalty Quest. Repeating it takes nothing more."""
        ...


class PenaltyQuests:
    """The Penalty Quest a player has to clear today, if any."""

    def __init__(self, tasks: AssignedTasks, repository: PenaltyRepository) -> None:
        self._tasks = tasks
        self._repository = repository

    async def on(self, user_id: int, day: date) -> TaskProgress | None:
        penalty = await self._repository.load(user_id, day)
        if penalty is None:
            return None
        excluded = await self._tasks.exclusions(user_id) or ()
        if not penalty.progress.complete and penalty.task_key in {task.key for task in excluded}:
            # Excluded since it was issued, e.g. after an injury: give another one.
            penalty = pick_penalty(await self._tasks.on(user_id, day) or (), excluded)
            await self._repository.replace(user_id, day, penalty)
        return penalty.progress

    async def record(self, user_id: int, day: date, done: int) -> bool:
        """Set the total. False if there is no Penalty Quest or the amount does not fit."""
        progress = await self.on(user_id, day)
        if progress is None or done not in progress.choices:
            return False
        penalty = Penalty(progress.task.key, progress.full, done)
        await self._repository.replace(user_id, day, penalty)
        return True


class EndOfDay:
    """Closes a player's days once they are over. Safe to repeat after a crash at any point."""

    def __init__(
        self, tasks: AssignedTasks, repository: PenaltyRepository, records: DayRecords
    ) -> None:
        self._tasks = tasks
        self._repository = repository
        self._records = records

    async def close_until(self, user_id: int, today: date) -> None:
        closed = await self._repository.closed(user_id)
        if closed is None:
            # The first day is free: it may have started minutes before midnight. Without
            # an answer about limits there is no quest yet, and so nothing to close.
            if await self._tasks.exclusions(user_id) is not None:
                await self._repository.close(user_id, ClosedDays(today))
            return
        while closed.through + DAY < today:
            closed = await self._close(user_id, closed, today)
            await self._repository.close(user_id, closed)

    async def _close(self, user_id: int, closed: ClosedDays, today: date) -> ClosedDays:
        """Settle the day after those already closed."""
        day = closed.through + DAY
        if await self._records.is_covered(user_id, day):
            return replace(closed, through=day)
        active = await self._records.is_active(user_id, day)
        closed = ClosedDays(day, 0 if active else closed.missed_in_a_row + 1)
        due = await self._repository.load(user_id, day)
        if due is not None and not due.progress.complete:
            await self._records.take_penalty_xp(user_id, day)
        # After downtime, the time for a penalty of an older day has already passed.
        if closed.away or day + DAY != today or await self._records.is_cleared(user_id, day):
            return closed
        assigned = await self._tasks.on(user_id, today)
        if assigned is not None:
            excluded = await self._tasks.exclusions(user_id) or ()
            await self._repository.issue(user_id, today, pick_penalty(assigned, excluded))
        return closed
