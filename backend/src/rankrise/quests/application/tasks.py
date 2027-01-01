from collections.abc import Collection, Mapping, Sequence
from datetime import date
from typing import Protocol

from rankrise.quests.domain.assignment import (
    assign_tasks,
    available_tasks,
    exclusions_among,
    max_exclusions,
    week_start,
)
from rankrise.quests.domain.catalog import CATALOG, EQUIPMENT, Equipment, Task
from rankrise.quests.domain.fitness import Fitness, personal_targets


class ExclusionRepository(Protocol):
    async def load(self, user_id: int) -> Sequence[str] | None:
        """The keys of tasks the player cannot do, or None if they have not said yet."""
        ...

    async def save(self, user_id: int, task_keys: Sequence[str]) -> None: ...


class EquipmentRepository(Protocol):
    async def load(self, user_id: int) -> Sequence[str] | None:
        """The keys of the equipment a player has, or None if they have not said yet."""
        ...

    async def save(self, user_id: int, equipment_keys: Sequence[str]) -> None: ...


class FitnessRepository(Protocol):
    async def load(self, user_id: int) -> Fitness | None:
        """None if the player has not said yet."""
        ...

    async def save(self, user_id: int, fitness: Fitness) -> None: ...


class WeekRepository(Protocol):
    async def load(self, user_id: int, monday: date) -> Mapping[str, int] | None:
        """The tasks a player's week began with, or None if it is not saved.

        Each key has the player's target at the lowest rank.
        """
        ...

    async def begin(
        self, user_id: int, monday: date, targets: Mapping[str, int]
    ) -> Mapping[str, int]:
        """Save the week, unless it is saved already. Returns what is saved."""
        ...


class Ranks(Protocol):
    """What the game context knows about a player's rank."""

    async def rank_index(self, user_id: int, day: date) -> int:
        """The rank that counts on a day, from 0 for the lowest.

        It stays the same from the moment the day before is closed.
        """
        ...


class AssignedTasks:
    """The four tasks the System gives a player each week, and what decides about them."""

    def __init__(
        self,
        exclusions: ExclusionRepository,
        equipment: EquipmentRepository,
        fitness: FitnessRepository,
        weeks: WeekRepository,
        ranks: Ranks,
    ) -> None:
        self._exclusions = exclusions
        self._equipment = equipment
        self._fitness = fitness
        self._weeks = weeks
        self._ranks = ranks

    async def equipment(self, user_id: int) -> tuple[Equipment, ...] | None:
        """What the player has at home, or None if they have not been asked yet."""
        keys = await self._equipment.load(user_id)
        return None if keys is None else tuple(item for item in EQUIPMENT if item.key in keys)

    async def equip(self, user_id: int, equipment: Collection[Equipment]) -> None:
        """Replace what the player has at home."""
        await self._equipment.save(user_id, [item.key for item in EQUIPMENT if item in equipment])

    async def fitness(self, user_id: int) -> Fitness | None:
        """How fit the player says they are, or None if they have not been asked yet."""
        return await self._fitness.load(user_id)

    async def set_fitness(self, user_id: int, fitness: Fitness) -> None:
        """Counts from the next week, so a quest already begun never changes."""
        await self._fitness.save(user_id, fitness)

    async def available(self, user_id: int) -> tuple[Task, ...]:
        """The tasks the player has the equipment for."""
        return available_tasks({item.key for item in await self.equipment(user_id) or ()})

    async def exclusions(self, user_id: int) -> tuple[Task, ...] | None:
        """In catalog order, or None if the player has not been asked yet."""
        keys = await self._exclusions.load(user_id)
        return None if keys is None else exclusions_among(await self.available(user_id), keys)

    async def exclude(self, user_id: int, tasks: Collection[Task]) -> None:
        """Replace what the player cannot do."""
        available = await self.available(user_id)
        keys = [task.key for task in available if task in tasks]
        if len(keys) > (allowed := max_exclusions(available)):
            raise ValueError(f"at most {allowed} tasks can be excluded")
        await self._exclusions.save(user_id, keys)

    async def ruled_out(self, user_id: int) -> tuple[Task, ...]:
        """What the player must not get: tasks they excluded or lack the equipment for."""
        owned = {item.key for item in await self.equipment(user_id) or ()}
        excluded = await self.exclusions(user_id) or ()
        return tuple(
            task
            for task in CATALOG
            if task in excluded or (task.equipment is not None and task.equipment not in owned)
        )

    async def on(self, user_id: int, day: date) -> tuple[Task, ...] | None:
        """The tasks for the player's local day, or None if they have not been asked yet.

        Their targets grow with the player's rank.
        """
        excluded_keys = await self._exclusions.load(user_id)
        if excluded_keys is None:
            return None
        targets = await self._week(user_id, week_start(day))
        rank = await self._ranks.rank_index(user_id, day)
        owned = {item.key for item in await self.equipment(user_id) or ()}
        # The week may have fewer tasks than the player can get by now, if they added equipment.
        offered = available_tasks(owned, [task for task in CATALOG if task.key in targets])
        excluded = exclusions_among(offered, excluded_keys)
        tasks = assign_tasks(
            user_id, day, {task.key: targets[task.key] for task in offered}, excluded
        )
        return tuple(task.at_rank(rank) for task in tasks)

    async def _week(self, user_id: int, monday: date) -> Mapping[str, int]:
        """The tasks the week can be made of, with the player's targets.

        Saved when first needed, and fixed from then on.
        """
        saved = await self._weeks.load(user_id, monday)
        if saved is not None:
            return saved
        targets = personal_targets(await self.available(user_id), await self.fitness(user_id))
        return await self._weeks.begin(user_id, monday, targets)
