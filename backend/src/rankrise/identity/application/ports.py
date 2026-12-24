from datetime import datetime
from typing import Protocol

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


class InviteRepository(Protocol):
    async def add(self, invite: Invite, now: datetime) -> None: ...
