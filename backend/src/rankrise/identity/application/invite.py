import secrets
from datetime import timedelta

from rankrise.identity.application.ports import InviteRepository
from rankrise.identity.domain.model import AccessPolicy, Invite, PlatformAccount
from rankrise.platform.clock import Clock

INVITE_LIFETIME = timedelta(days=7)
# A group link can be posted where many people see it.
GROUP_INVITE_LIFETIME = timedelta(days=90)
GROUP_INVITE_PLAYERS = 30


class CreateInvite:
    """Issue an invite code for one player or for a group. Only admins may."""

    def __init__(self, repository: InviteRepository, policy: AccessPolicy, clock: Clock) -> None:
        self._repository = repository
        self._policy = policy
        self._clock = clock

    def allowed(self, account: PlatformAccount) -> bool:
        return self._policy.is_admin(account)

    async def __call__(self, account: PlatformAccount, *, group: bool = False) -> Invite | None:
        """The new invite, or None if the account is not an admin.

        A new group invite closes the one before, so a link that spread too far can be stopped.
        """
        if not self.allowed(account):
            return None
        now = self._clock.now()
        # 72 random bits, in characters Telegram allows in a t.me/<bot>?start=<code> link.
        code = secrets.token_urlsafe(9)
        if group:
            invite = Invite(code, now + GROUP_INVITE_LIFETIME, GROUP_INVITE_PLAYERS)
        else:
            invite = Invite(code, now + INVITE_LIFETIME)
        await self._repository.add(invite, now)
        return invite
