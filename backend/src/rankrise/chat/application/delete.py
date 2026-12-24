from typing import Protocol

from rankrise.chat.domain import voice
from rankrise.identity.api import CONFIRMATION_WINDOW, DeletionOutcome, PlatformAccount

CONFIRMATION = "confirm"


class DeletePlayerPort(Protocol):
    async def __call__(self, account: PlatformAccount, *, confirmed: bool) -> DeletionOutcome: ...


class DeleteCommand:
    """/delete on any platform: explain, then erase the player on a prompt `/delete confirm`."""

    def __init__(self, delete_player: DeletePlayerPort) -> None:
        self._delete_player = delete_player

    async def __call__(self, account: PlatformAccount, argument: str | None) -> str | None:
        """The reply to send, or None to stay silent (not a player)."""
        confirmed = argument is not None and argument.strip().lower() == CONFIRMATION
        match await self._delete_player(account, confirmed=confirmed):
            case DeletionOutcome.NEEDS_CONFIRMATION:
                return voice.deletion_warning(f"/delete {CONFIRMATION}", CONFIRMATION_WINDOW)
            case DeletionOutcome.DELETED:
                return voice.deletion_done()
            case DeletionOutcome.UNAVAILABLE:
                return voice.deletion_unavailable()
            case DeletionOutcome.NOT_REGISTERED:
                return None
