from collections.abc import Awaitable, Callable
from typing import Protocol

from rankrise.chat.application.navigation import (
    INVITE,
    ISSUE_GROUP_INVITE,
    ISSUE_INVITE,
    SETTINGS,
    back,
)
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply
from rankrise.identity.api import (
    GROUP_INVITE_LIFETIME,
    GROUP_INVITE_PLAYERS,
    INVITE_LIFETIME,
    Invite,
    PlatformAccount,
)

INVITE_PREFIX = "invite:"


class CreateInvitePort(Protocol):
    def allowed(self, account: PlatformAccount) -> bool: ...

    async def __call__(self, account: PlatformAccount, *, group: bool = False) -> Invite | None: ...


class InviteMenu:
    """/invite on any platform: give an admin a new link for one player or for a group."""

    def __init__(self, create_invite: CreateInvitePort) -> None:
        self._create_invite = create_invite

    def open(self, account: PlatformAccount) -> Reply | None:
        """Creates nothing yet. None to stay silent (not an admin)."""
        if not self._create_invite.allowed(account):
            return None
        links = (Button("Personal link", ISSUE_INVITE), Button("Group link", ISSUE_GROUP_INVITE))
        text = voice.invite_offer(INVITE_LIFETIME, GROUP_INVITE_PLAYERS, GROUP_INVITE_LIFETIME)
        return Reply(text, (links, (back(SETTINGS),)))

    async def press(
        self, account: PlatformAccount, action: str, link_for: Callable[[str], Awaitable[str]]
    ) -> Reply | None:
        if action not in (ISSUE_INVITE, ISSUE_GROUP_INVITE):
            return self.open(account)
        invite = await self._create_invite(account, group=action == ISSUE_GROUP_INVITE)
        if invite is None:
            return None
        link = await link_for(invite.code)
        text = voice.invite_issued(link, invite.expires_at, invite.max_players)
        return Reply(text, ((back(INVITE),),))
