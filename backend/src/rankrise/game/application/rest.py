from collections.abc import Collection, Mapping, Sequence
from datetime import date, timedelta
from typing import Protocol

from rankrise.game.domain.rest import Cover, RestStatus, rest_status


class RestRepository(Protocol):
    async def covered_days(self, user_id: int) -> Mapping[date, Cover]: ...

    async def cover(self, user_id: int, days: Sequence[date], cover: Cover) -> None:
        """Cover these days, replacing what covered them before."""
        ...

    async def uncover_from(self, user_id: int, day: date) -> None:
        """Remove the cover of this day and all later ones."""
        ...


class ClearedDays(Protocol):
    async def cleared_days(self, user_id: int) -> Collection[date]: ...


class Rest:
    """Rest shields and sick mode. What the rules do not allow changes nothing."""

    def __init__(self, repository: RestRepository, awards: ClearedDays) -> None:
        self._repository = repository
        self._awards = awards

    async def status(self, user_id: int, today: date) -> RestStatus:
        return rest_status(
            await self._repository.covered_days(user_id),
            await self._awards.cleared_days(user_id),
            today,
        )

    async def use_shield(self, user_id: int, today: date) -> None:
        if (await self.status(user_id, today)).can_use_shield:
            await self._repository.cover(user_id, [today], Cover.SHIELD)

    async def take_back_shield(self, user_id: int, today: date) -> None:
        if (await self.status(user_id, today)).cover is Cover.SHIELD:
            await self._repository.uncover_from(user_id, today)

    async def start_sick_mode(self, user_id: int, today: date) -> None:
        """Cover today and the days left. A shield used today is given back."""
        status = await self.status(user_id, today)
        if status.can_start_sick_mode:
            days = [today + timedelta(days=ahead) for ahead in range(status.sick_days_left)]
            await self._repository.cover(user_id, days, Cover.SICK)

    async def end_sick_mode(self, user_id: int, today: date) -> None:
        """Today counts again; the sick days before it stay covered."""
        if (await self.status(user_id, today)).cover is Cover.SICK:
            await self._repository.uncover_from(user_id, today)
