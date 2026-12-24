from collections.abc import Sequence
from typing import Protocol

from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply
from rankrise.chat.domain.timezones import REGIONS, cities_by_time, find_city
from rankrise.identity.api import PlatformAccount, Player
from rankrise.platform.clock import Clock

ACTION_PREFIX = "tz:"
BACK = "tz:regions"
REGION = "tz:region:"
SET = "tz:set:"


class PlayerSettingsPort(Protocol):
    async def find(self, account: PlatformAccount) -> Player | None: ...

    async def set_timezone(self, account: PlatformAccount, timezone: str) -> Player | None: ...


def _in_pairs(buttons: Sequence[Button]) -> tuple[tuple[Button, ...], ...]:
    return tuple(tuple(buttons[i : i + 2]) for i in range(0, len(buttons), 2))


def region_buttons() -> tuple[tuple[Button, ...], ...]:
    return _in_pairs([Button(region, REGION + region) for region in REGIONS])


class TimezoneMenu:
    """/timezone on any platform: pick a region, then a city, with buttons."""

    def __init__(self, settings: PlayerSettingsPort, clock: Clock) -> None:
        self._settings = settings
        self._clock = clock

    async def open(self, account: PlatformAccount) -> Reply | None:
        """The menu, or None to stay silent (not a player)."""
        player = await self._settings.find(account)
        if player is None:
            return None
        current = player.timezone if player.timezone_confirmed else None
        return Reply(voice.choose_region(current), region_buttons())

    async def press(self, account: PlatformAccount, action: str) -> Reply | None:
        """What the menu becomes after a button, or None if there is nothing to change."""
        if action == BACK:
            return await self.open(account)
        if action.startswith(REGION):
            return await self._cities(account, action.removeprefix(REGION))
        return await self._set(account, action.removeprefix(SET))

    async def _cities(self, account: PlatformAccount, region: str) -> Reply | None:
        if region not in REGIONS or await self._settings.find(account) is None:
            return None
        now = self._clock.now()
        buttons = [
            Button(f"{city.name} · {city.local_time(now):%H:%M}", SET + city.timezone)
            for city in cities_by_time(region, now)
        ]
        back = (Button("« Regions", BACK),)
        return Reply(voice.choose_city(region), (*_in_pairs(buttons), back))

    async def _set(self, account: PlatformAccount, timezone: str) -> Reply | None:
        city = find_city(timezone)
        if city is None or await self._settings.set_timezone(account, city.timezone) is None:
            return None
        return Reply(voice.timezone_set(city.name, city.local_time(self._clock.now())))
