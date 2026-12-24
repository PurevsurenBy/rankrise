from typing import Protocol

from rankrise.chat.application.timezone import region_buttons
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Reply
from rankrise.identity.api import PlatformAccount, RegistrationOutcome, RegistrationResult


class RegisterPlayerPort(Protocol):
    async def __call__(
        self, account: PlatformAccount, display_name: str, invite_code: str | None = None
    ) -> RegistrationResult: ...


class StartCommand:
    """/start on any platform: register the player if allowed and greet them."""

    def __init__(self, register: RegisterPlayerPort, build: voice.BuildInfo) -> None:
        self._register = register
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
        player = result.player
        if result.outcome is RegistrationOutcome.REGISTERED:
            return Reply(voice.welcome_new(player.display_name, self._build), region_buttons())
        text = voice.welcome_back(
            player.display_name, self._build, timezone_confirmed=player.timezone_confirmed
        )
        return Reply(text, () if player.timezone_confirmed else region_buttons())
