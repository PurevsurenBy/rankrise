from rankrise.identity.application.ports import PlayerRepository
from rankrise.identity.domain.model import PlatformAccount, Player


class PlayerSettings:
    """Read and change what a player can set about themselves."""

    def __init__(self, repository: PlayerRepository) -> None:
        self._repository = repository

    async def find(self, account: PlatformAccount) -> Player | None:
        return await self._repository.find_by_account(account)

    async def set_timezone(self, account: PlatformAccount, timezone: str) -> Player | None:
        """The updated player, or None if the account is not registered."""
        return await self._repository.set_timezone(account, timezone)
