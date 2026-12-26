from collections.abc import Callable
from zoneinfo import ZoneInfo

from rankrise.chat.application.navigation import DELETE, INVITE, LIMITS, MAIN, TIMEZONE, back
from rankrise.chat.application.quest import AssignedTasksPort, FindPlayerPort, ask_limits
from rankrise.chat.application.region import ask_region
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
            return ask_limits()
        text = voice.settings(
            player.timezone,
            self._clock.now().astimezone(ZoneInfo(player.timezone)),
            [task.name for task in excluded],
            notice,
        )
        invite = (Button("Invite", INVITE),) if self._may_invite(account) else ()
        rows = (
            (Button("Limits", LIMITS), Button("Timezone", TIMEZONE)),
            (*invite, Button("Delete data", DELETE)),
            (back(MAIN),),
        )
        return Reply(text, rows)
