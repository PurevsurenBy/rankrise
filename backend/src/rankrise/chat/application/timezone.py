from typing import Protocol

from rankrise.chat.application.navigation import TIMEZONE, back
from rankrise.chat.application.region import REGION, ask_region
from rankrise.chat.application.settings import SettingsMenu
from rankrise.chat.application.setup import AssignedTasksPort, equipment_step, is_ready
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply, in_pages, in_pairs
from rankrise.chat.domain.timezones import REGIONS, cities_by_time, find_city
from rankrise.identity.api import PlatformAccount, Player
from rankrise.platform.clock import Clock

ACTION_PREFIX = "tz:"
SET = "tz:set:"


class PlayerSettingsPort(Protocol):
    async def find(self, account: PlatformAccount) -> Player | None: ...

    async def set_timezone(self, account: PlatformAccount, timezone: str) -> Player | None: ...


class TimezoneMenu:
    """/timezone on any platform: pick a region, then a city, with buttons."""

    def __init__(
        self,
        settings: PlayerSettingsPort,
        tasks: AssignedTasksPort,
        settings_menu: SettingsMenu,
        clock: Clock,
    ) -> None:
        self._settings = settings
        self._settings_menu = settings_menu
        self._tasks = tasks
        self._clock = clock

    async def open(self, account: PlatformAccount) -> Reply | None:
        """The menu, or None to stay silent (not a player)."""
        player = await self._settings.find(account)
        if player is None:
            return None
        return ask_region(player.timezone if player.timezone_confirmed else None)

    async def press(self, account: PlatformAccount, action: str) -> Reply | None:
        """What the menu becomes after a button, or None if there is nothing to change."""
        if action == TIMEZONE:
            return await self.open(account)
        if action.startswith(REGION):
            return await self._cities(account, action.removeprefix(REGION))
        return await self._set(account, action.removeprefix(SET))

    async def _cities(self, account: PlatformAccount, choice: str) -> Reply | None:
        """`choice` is <region>:<page>, or only <region> for the first page."""
        region, _, number = choice.partition(":")
        if region not in REGIONS or await self._settings.find(account) is None:
            return None
        now = self._clock.now()
        buttons = [
            Button(f"{city.name} · {city.local_time(now):%H:%M}", SET + city.timezone)
            for city in cities_by_time(region, now)
        ]
        pages = in_pages(in_pairs(buttons))
        page = min(int(number), len(pages) - 1) if number.isdecimal() else 0
        way = [back(TIMEZONE)]
        if page > 0:
            way.insert(0, Button("‹ Earlier", f"{REGION}{region}:{page - 1}"))
        if page + 1 < len(pages):
            way.append(Button("Later ›", f"{REGION}{region}:{page + 1}"))
        return Reply(voice.choose_city(region), (*pages[page], tuple(way)))

    async def _set(self, account: PlatformAccount, timezone: str) -> Reply | None:
        city = find_city(timezone)
        if city is None:
            return None
        player = await self._settings.set_timezone(account, city.timezone)
        if player is None:
            return None
        if await is_ready(self._tasks, player.user_id):
            return await self._settings_menu.show(account, voice.timezone_set(city.name))
        # Onboarding goes straight on to the player's equipment.
        step = await equipment_step(self._tasks, player.user_id)
        local_time = city.local_time(self._clock.now())
        text = voice.next_after_timezone(city.name, local_time, step.instruction)
        return Reply(text, step.reply.rows)
