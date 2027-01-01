from collections.abc import Callable
from zoneinfo import ZoneInfo

from rankrise.chat.application.navigation import (
    DELETE,
    EQUIPMENT_MENU,
    FITNESS,
    INVITE,
    LIMITS,
    MAIN,
    TIMEZONE,
    back,
)
from rankrise.chat.application.quest import FindPlayerPort
from rankrise.chat.application.region import ask_region
from rankrise.chat.application.setup import AssignedTasksPort, next_step
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply
from rankrise.identity.api import PlatformAccount
from rankrise.platform.clock import Clock


class SettingsMenu:
    """What a player can change, and for admins the way to invites."""

    def __init__(
        self,
        players: FindPlayerPort,
        tasks: AssignedTasksPort,
        may_invite: Callable[[PlatformAccount], bool],
        clock: Clock,
    ) -> None:
        self._players = players
        self._tasks = tasks
        self._may_invite = may_invite
        self._clock = clock

    async def show(self, account: PlatformAccount, notice: str | None = None) -> Reply | None:
        """The settings, or what onboarding still needs. None to stay silent (not a player)."""
        player = await self._players.find(account)
        if player is None:
            return None
        if not player.timezone_confirmed:
            return ask_region()
        excluded = await self._tasks.exclusions(player.user_id)
        if excluded is None:
            return (await next_step(self._tasks, player.user_id)).reply
        owned = await self._tasks.equipment(player.user_id) or ()
        fitness = await self._tasks.fitness(player.user_id)
        text = voice.settings(
            player.timezone,
            self._clock.now().astimezone(ZoneInfo(player.timezone)),
            [item.name for item in owned],
            f"strength {fitness.strength}, endurance {fitness.endurance}" if fitness else None,
            [task.name for task in excluded],
            notice,
        )
        invite = (Button("Invite", INVITE),) if self._may_invite(account) else ()
        rows = (
            (Button("Equipment", EQUIPMENT_MENU), Button("Fitness", FITNESS)),
            (Button("Limits", LIMITS), Button("Timezone", TIMEZONE)),
            (*invite, Button("Delete data", DELETE)),
            (back(MAIN),),
        )
        return Reply(text, rows)
