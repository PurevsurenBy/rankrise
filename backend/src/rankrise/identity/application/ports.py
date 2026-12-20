from datetime import datetime
from typing import Protocol

from rankrise.identity.domain.model import PlatformAccount, Player


class PlayerRepository(Protocol):
    async def find_by_account(self, account: PlatformAccount) -> Player | None: ...

    async def create(
        self, account: PlatformAccount, display_name: str, timezone: str, now: datetime
    ) -> Player:
        """Create a user and its identity, or return the existing player for that identity."""
        ...
