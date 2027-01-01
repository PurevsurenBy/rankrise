from typing import Protocol

from rankrise.chat.application.menu import MainMenu
from rankrise.chat.application.region import region_buttons
from rankrise.chat.application.setup import AssignedTasksPort, is_ready, next_step
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Reply, Rows
from rankrise.identity.api import (
    PlatformAccount,
    Player,
    RegistrationOutcome,
    RegistrationResult,
)


class RegisterPlayerPort(Protocol):
    async def __call__(
        self, account: PlatformAccount, display_name: str, invite_code: str | None = None
    ) -> RegistrationResult: ...


class StartCommand:
    """/start on any platform: register the player if allowed, then onboarding or the menu."""

    def __init__(
        self,
        register: RegisterPlayerPort,
        tasks: AssignedTasksPort,
        main_menu: MainMenu,
        build: voice.BuildInfo,
    ) -> None:
        self._register = register
        self._tasks = tasks
        self._main_menu = main_menu
        self._build = build

    async def __call__(
        self, account: PlatformAccount, display_name: str, invite_code: str | None = None
    ) -> Reply | None:
        """The reply to send, or None to stay silent (not invited)."""
        result = await self._register(account, display_name, invite_code)
        if result.outcome is RegistrationOutcome.INVALID_INVITE:
            return Reply(voice.invite_rejected())
        if result.player is None:
            return None
        name = result.player.display_name
        onboarding = await self._onboarding(result.player)
        if onboarding is None:
            return await self._main_menu.of(result.player)
        next_step, rows = onboarding
        if result.outcome is RegistrationOutcome.REGISTERED:
            return Reply(voice.welcome_new(name, self._build, next_step), rows)
        return Reply(voice.welcome_back(name, self._build, next_step), rows)

    async def _onboarding(self, player: Player) -> tuple[str, Rows] | None:
        """The first part still to do, or None once it is complete."""
        if not player.timezone_confirmed:
            return voice.CHOOSE_REGION, region_buttons()
        if await is_ready(self._tasks, player.user_id):
            return None
        step = await next_step(self._tasks, player.user_id)
        return step.instruction, step.reply.rows
