from collections.abc import Awaitable, Callable
from typing import Protocol

from rankrise.chat.domain import voice
from rankrise.identity.api import Invite, PlatformAccount


class CreateInvitePort(Protocol):
    async def __call__(self, account: PlatformAccount) -> Invite | None: ...


class InviteCommand:
    """/invite on any platform: give an admin a new single-use invite link."""

    def __init__(self, create_invite: CreateInvitePort) -> None:
        self._create_invite = create_invite

    async def __call__(
        self, account: PlatformAccount, link_for: Callable[[str], Awaitable[str]]
    ) -> str | None:
        """The reply to send, or None to stay silent (not an admin)."""
        invite = await self._create_invite(account)
        if invite is None:
            return None
        return voice.invite_issued(await link_for(invite.code), invite.expires_at)
