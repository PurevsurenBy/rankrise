from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from rankrise.identity.domain.deletion import IdentityHasher, Tombstone
from rankrise.identity.domain.model import Invite, PlatformAccount, Player


class PlayerRepository(Protocol):
    async def find_by_account(self, account: PlatformAccount) -> Player | None: ...

    async def create(
        self, account: PlatformAccount, display_name: str, timezone: str, now: datetime
    ) -> Player:
        """Create a user and its identity, or return the existing player for that identity."""
        ...

    async def create_with_invite(
        self, code: str, account: PlatformAccount, display_name: str, timezone: str, now: datetime
    ) -> Player | None:
        """Use up the invite and create the player in one step.

        None if the code is unknown, used or expired. An account that is already
        registered gets its existing player.
        """
        ...

    async def set_timezone(self, account: PlatformAccount, timezone: str) -> Player | None: ...


class InviteRepository(Protocol):
    async def add(self, invite: Invite, now: datetime) -> None: ...


class DeletionRepository(Protocol):
    async def is_registered(self, account: PlatformAccount) -> bool: ...

    async def delete(self, account: PlatformAccount, hasher: IdentityHasher, now: datetime) -> bool:
        """Remove the player and leave a tombstone for each of their accounts, in one step."""
        ...

    async def add_tombstones(self, tombstones: Sequence[Tombstone]) -> None: ...

    async def purge_tombstoned(self, hasher: IdentityHasher) -> int:
        """Remove players whose account was deleted after it was registered."""
        ...
