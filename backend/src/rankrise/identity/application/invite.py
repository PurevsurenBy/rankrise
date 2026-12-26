import secrets
from datetime import timedelta

from rankrise.identity.application.ports import InviteRepository
from rankrise.identity.domain.model import AccessPolicy, Invite, PlatformAccount
from rankrise.platform.clock import Clock

INVITE_LIFETIME = timedelta(days=7)


class CreateInvite:
    """Issue a single-use invite code. Only admins may."""

    def __init__(self, repository: InviteRepository, policy: AccessPolicy, clock: Clock) -> None:
        self._repository = repository
        self._policy = policy
        self._clock = clock

    def allowed(self, account: PlatformAccount) -> bool:
        return self._policy.is_admin(account)

    async def __call__(self, account: PlatformAccount) -> Invite | None:
        """The new invite, or None if the account is not an admin."""
        if not self.allowed(account):
            return None
        now = self._clock.now()
        # 72 random bits, in characters Telegram allows in a t.me/<bot>?start=<code> link.
        invite = Invite(code=secrets.token_urlsafe(9), expires_at=now + INVITE_LIFETIME)
        await self._repository.add(invite, now)
        return invite
