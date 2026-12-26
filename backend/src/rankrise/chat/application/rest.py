from datetime import date
from typing import Protocol

from rankrise.chat.application.navigation import MAIN, REST, back
from rankrise.chat.application.quest import FindPlayerPort, local_day
from rankrise.chat.application.region import ask_region
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply, Rows
from rankrise.game.api import SHIELDS_PER_WEEK, Cover, RestStatus
from rankrise.identity.api import PlatformAccount
from rankrise.platform.clock import Clock

# rest:<choice>:<day>. The day keeps a button in yesterday's message from covering today.
PREFIX = "rest:"
USE_SHIELD = "shield"
TAKE_BACK_SHIELD = "unshield"
START_SICK_MODE = "sick"
END_SICK_MODE = "well"


class RestPort(Protocol):
    async def status(self, user_id: int, today: date) -> RestStatus: ...

    async def use_shield(self, user_id: int, today: date) -> None: ...

    async def take_back_shield(self, user_id: int, today: date) -> None: ...

    async def start_sick_mode(self, user_id: int, today: date) -> None: ...

    async def end_sick_mode(self, user_id: int, today: date) -> None: ...


def rest_buttons(status: RestStatus, today: date) -> Rows:
    choices = [
        ("Use a rest shield", USE_SHIELD, status.can_use_shield),
        ("Take back the shield", TAKE_BACK_SHIELD, status.cover is Cover.SHIELD),
        ("Start sick mode", START_SICK_MODE, status.can_start_sick_mode),
        ("End sick mode", END_SICK_MODE, status.cover is Cover.SICK),
    ]
    rows = [
        (Button(label, f"{PREFIX}{choice}:{today}"),)
        for label, choice, offered in choices
        if offered
    ]
    return (*rows, (back(MAIN),))


class RestMenu:
    """/rest on any platform: days off that do not break the streak."""

    def __init__(self, players: FindPlayerPort, rest: RestPort, clock: Clock) -> None:
        self._players = players
        self._rest = rest
        self._clock = clock

    async def press(self, account: PlatformAccount, action: str = REST) -> Reply | None:
        """Open the screen or act on a button. None to stay silent (not a player)."""
        player = await self._players.find(account)
        if player is None:
            return None
        if not player.timezone_confirmed:
            return ask_region()
        today = local_day(player, self._clock)
        choice, _, day = action.removeprefix(PREFIX).partition(":")
        act = {
            USE_SHIELD: self._rest.use_shield,
            TAKE_BACK_SHIELD: self._rest.take_back_shield,
            START_SICK_MODE: self._rest.start_sick_mode,
            END_SICK_MODE: self._rest.end_sick_mode,
        }.get(choice)
        outdated = act is not None and day != str(today)
        if act is not None and not outdated:
            await act(player.user_id, today)
        status = await self._rest.status(player.user_id, today)
        text = voice.rest(
            shield=status.cover is Cover.SHIELD,
            sick_until=status.sick_until,
            cleared=status.cleared,
            shields_left=status.shields_left,
            shields=SHIELDS_PER_WEEK,
            sick_days_left=status.sick_days_left,
            notice=voice.DAY_OVER if outdated else None,
        )
        return Reply(text, rest_buttons(status, today))
