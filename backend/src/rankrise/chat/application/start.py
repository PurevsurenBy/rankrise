from typing import Protocol

from rankrise.chat.domain import voice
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
    ) -> str | None:
        """The reply to send, or None to stay silent (not invited)."""
        result = await self._register(account, display_name, invite_code)
        if result.outcome is RegistrationOutcome.INVALID_INVITE:
            return voice.invite_rejected()
        if result.player is None:
            return None
        name = result.player.display_name
        if result.outcome is RegistrationOutcome.REGISTERED:
            return voice.welcome_new(name, self._build)
        return voice.welcome_back(name, self._build)
