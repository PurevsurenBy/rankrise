from collections.abc import Sequence
from datetime import datetime, timedelta
from enum import StrEnum

from rankrise.identity.application.ports import DeletionRepository
from rankrise.identity.domain.deletion import IdentityHasher, Tombstone
from rankrise.identity.domain.model import PlatformAccount
from rankrise.platform.clock import Clock

CONFIRMATION_WINDOW = timedelta(minutes=10)


class DeletionOutcome(StrEnum):
    NOT_REGISTERED = "not_registered"
    NEEDS_CONFIRMATION = "needs_confirmation"
    UNAVAILABLE = "unavailable"
    DELETED = "deleted"


class DeletePlayer:
    """Erase a player and everything they own, leaving only a tombstone per account.

    A confirmation counts only shortly after a request, so nobody skips the warning.
    Requests are kept in memory: after a restart the player is simply warned again.
    """

    def __init__(
        self, repository: DeletionRepository, clock: Clock, hasher: IdentityHasher | None
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._hasher = hasher
        self._requested_at: dict[PlatformAccount, datetime] = {}

    async def __call__(self, account: PlatformAccount, *, confirmed: bool) -> DeletionOutcome:
        if not await self._repository.is_registered(account):
            return DeletionOutcome.NOT_REGISTERED
        if self._hasher is None:
            # Without a tombstone, restoring a backup would bring the player back.
            return DeletionOutcome.UNAVAILABLE
        now = self._clock.now()
        requested_at = self._requested_at.pop(account, None)
        if not confirmed or requested_at is None or now - requested_at > CONFIRMATION_WINDOW:
            self._requested_at[account] = now
            return DeletionOutcome.NEEDS_CONFIRMATION
        deleted = await self._repository.delete(account, self._hasher, now)
        return DeletionOutcome.DELETED if deleted else DeletionOutcome.NOT_REGISTERED


class ReapplyDeletions:
    """After restoring a backup, delete again every player who had been deleted since."""

    def __init__(self, repository: DeletionRepository, hasher: IdentityHasher) -> None:
        self._repository = repository
        self._hasher = hasher

    async def __call__(self, newer_tombstones: Sequence[Tombstone] = ()) -> int:
        """Add tombstones the backup does not have, then purge. Returns the players removed."""
        await self._repository.add_tombstones(newer_tombstones)
        return await self._repository.purge_tombstoned(self._hasher)
