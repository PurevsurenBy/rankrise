from dataclasses import dataclass
from enum import StrEnum

from rankrise.identity.application.ports import PlayerRepository
from rankrise.identity.domain.model import AccessPolicy, PlatformAccount, Player
from rankrise.platform.clock import Clock


class RegistrationOutcome(StrEnum):
    REGISTERED = "registered"
    RETURNING = "returning"
    NOT_INVITED = "not_invited"
    INVALID_INVITE = "invalid_invite"


@dataclass(frozen=True, slots=True)
class RegistrationResult:
    outcome: RegistrationOutcome
    player: Player | None


class RegisterPlayer:
    """Idempotent registration: the same account always maps to the same player."""

    def __init__(
        self,
        repository: PlayerRepository,
        policy: AccessPolicy,
        clock: Clock,
        default_timezone: str,
    ) -> None:
        self._repository = repository
        self._policy = policy
        self._clock = clock
        self._default_timezone = default_timezone

    async def __call__(
        self, account: PlatformAccount, display_name: str, invite_code: str | None = None
    ) -> RegistrationResult:
        existing = await self._repository.find_by_account(account)
        if existing is not None:
            return RegistrationResult(RegistrationOutcome.RETURNING, existing)
        now = self._clock.now()
        if self._policy.is_admin(account):
            player = await self._repository.create(
                account, display_name, self._default_timezone, now
            )
            return RegistrationResult(RegistrationOutcome.REGISTERED, player)
        if invite_code is None:
            return RegistrationResult(RegistrationOutcome.NOT_INVITED, None)
        invited = await self._repository.create_with_invite(
            invite_code, account, display_name, self._default_timezone, now
        )
        if invited is None:
            return RegistrationResult(RegistrationOutcome.INVALID_INVITE, None)
        return RegistrationResult(RegistrationOutcome.REGISTERED, invited)
