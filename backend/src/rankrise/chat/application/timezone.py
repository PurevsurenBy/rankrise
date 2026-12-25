from typing import Protocol

from rankrise.chat.application.quest import QuestMenu, limit_buttons
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply, Rows, in_pairs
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


def region_buttons() -> Rows:
    return in_pairs([Button(region, REGION + region) for region in REGIONS])


class TimezoneMenu:
    """/timezone on any platform: pick a region, then a city, with buttons."""

    def __init__(self, settings: PlayerSettingsPort, quest: QuestMenu, clock: Clock) -> None:
        self._settings = settings
        self._quest = quest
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
        return Reply(voice.choose_city(region), (*in_pairs(buttons), back))

    async def _set(self, account: PlatformAccount, timezone: str) -> Reply | None:
        city = find_city(timezone)
        if city is None:
            return None
        player = await self._settings.set_timezone(account, city.timezone)
        if player is None:
            return None
        local_time = city.local_time(self._clock.now())
        if await self._quest.is_ready(player):
            return Reply(voice.timezone_set(city.name, local_time))
        # Onboarding goes straight on to the player's limits.
        text = voice.timezone_set(city.name, local_time, next_step=voice.STATE_LIMITS)
        return Reply(text, limit_buttons())
