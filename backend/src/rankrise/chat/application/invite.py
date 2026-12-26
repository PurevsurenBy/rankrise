from collections.abc import Awaitable, Callable
from typing import Protocol

from rankrise.chat.application.navigation import INVITE, ISSUE_INVITE, SETTINGS, back
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply
from rankrise.identity.api import INVITE_LIFETIME, Invite, PlatformAccount

INVITE_PREFIX = "invite:"


class CreateInvitePort(Protocol):
    def allowed(self, account: PlatformAccount) -> bool: ...

    async def __call__(self, account: PlatformAccount) -> Invite | None: ...


class InviteMenu:
    """/invite on any platform: give an admin a new single-use invite link."""

    def __init__(self, create_invite: CreateInvitePort) -> None:
        self._create_invite = create_invite

    def open(self, account: PlatformAccount) -> Reply | None:
        """Creates nothing yet. None to stay silent (not an admin)."""
        if not self._create_invite.allowed(account):
            return None
        rows = ((Button("Issue link", ISSUE_INVITE),), (back(SETTINGS),))
        return Reply(voice.invite_offer(INVITE_LIFETIME), rows)

    async def press(
        self, account: PlatformAccount, action: str, link_for: Callable[[str], Awaitable[str]]
    ) -> Reply | None:
        if action != ISSUE_INVITE:
            return self.open(account)
        invite = await self._create_invite(account)
        if invite is None:
            return None
        text = voice.invite_issued(await link_for(invite.code), invite.expires_at)
        return Reply(text, ((back(INVITE),),))
