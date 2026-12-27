from collections.abc import Collection, Sequence
from datetime import date
from typing import Protocol

from rankrise.quests.domain.assignment import MAX_EXCLUSIONS, assign_tasks
from rankrise.quests.domain.catalog import CATALOG, Task


class ExclusionRepository(Protocol):
    async def load(self, user_id: int) -> Sequence[str] | None:
        """The keys of tasks the player cannot do, or None if they have not said yet."""
        ...

    async def save(self, user_id: int, task_keys: Sequence[str]) -> None: ...


class Ranks(Protocol):
    """What the game context knows about a player's rank."""

    async def rank_index(self, user_id: int, day: date) -> int:
        """The rank that counts on a day, from 0 for the lowest.

        It stays the same from the moment the day before is closed.
        """
        ...


class AssignedTasks:
    """The four tasks the System gives a player each week, and what they cannot do."""

    def __init__(self, repository: ExclusionRepository, ranks: Ranks) -> None:
        self._repository = repository
        self._ranks = ranks

    async def exclusions(self, user_id: int) -> tuple[Task, ...] | None:
        """In catalog order, or None if the player has not been asked yet."""
        keys = await self._repository.load(user_id)
        return None if keys is None else tuple(task for task in CATALOG if task.key in keys)

    async def exclude(self, user_id: int, tasks: Collection[Task]) -> None:
        """Replace what the player cannot do."""
        keys = [task.key for task in CATALOG if task in tasks]
        if len(keys) > MAX_EXCLUSIONS:
            raise ValueError(f"at most {MAX_EXCLUSIONS} tasks can be excluded")
        await self._repository.save(user_id, keys)

    async def on(self, user_id: int, day: date) -> tuple[Task, ...] | None:
        """The tasks for the player's local day, or None if they have not been asked yet.

        Their targets grow with the player's rank.
        """
        excluded = await self.exclusions(user_id)
        if excluded is None:
            return None
        rank = await self._ranks.rank_index(user_id, day)
        return tuple(task.at_rank(rank) for task in assign_tasks(user_id, day, excluded))
