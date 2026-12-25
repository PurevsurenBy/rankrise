from typing import Protocol

from rankrise.chat.application.quest import QuestMenu, limit_buttons
from rankrise.chat.application.timezone import region_buttons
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
    """/start on any platform: register the player if allowed and greet them."""

    def __init__(
        self, register: RegisterPlayerPort, quest: QuestMenu, build: voice.BuildInfo
    ) -> None:
        self._register = register
        self._quest = quest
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
        next_step, rows = await self._next_step(result.player)
        if result.outcome is RegistrationOutcome.REGISTERED:
            return Reply(voice.welcome_new(name, self._build, next_step), rows)
        return Reply(voice.welcome_back(name, self._build, next_step), rows)

    async def _next_step(self, player: Player) -> tuple[str, Rows]:
        """The first part of onboarding still to do."""
        if not player.timezone_confirmed:
            return voice.CHOOSE_REGION, region_buttons()
        if not await self._quest.is_ready(player):
            return voice.STATE_LIMITS, limit_buttons()
        return voice.ONBOARDED, ()
