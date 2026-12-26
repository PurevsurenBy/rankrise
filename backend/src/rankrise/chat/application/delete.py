from typing import Protocol

from rankrise.chat.application.navigation import ERASE, SETTINGS, back
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply
from rankrise.identity.api import CONFIRMATION_WINDOW, DeletionOutcome, PlatformAccount

DELETE_PREFIX = "delete:"


class DeletePlayerPort(Protocol):
    async def __call__(self, account: PlatformAccount, *, confirmed: bool) -> DeletionOutcome: ...


class DeleteMenu:
    """/delete on any platform: explain, then erase the player on a prompt second tap.

    Open to every player, even before onboarding is complete.
    """

    def __init__(self, delete_player: DeletePlayerPort) -> None:
        self._delete_player = delete_player

    async def open(self, account: PlatformAccount) -> Reply | None:
        """The warning, or None to stay silent (not a player)."""
        return await self._ask(account, confirmed=False)

    async def press(self, account: PlatformAccount, action: str) -> Reply | None:
        return await self._ask(account, confirmed=action == ERASE)

    async def _ask(self, account: PlatformAccount, *, confirmed: bool) -> Reply | None:
        match await self._delete_player(account, confirmed=confirmed):
            case DeletionOutcome.NEEDS_CONFIRMATION:
                # A confirmation that is not accepted came too late, or after a restart.
                text = voice.deletion_warning(CONFIRMATION_WINDOW, expired=confirmed)
                rows = ((Button("Erase everything", ERASE),), (back(SETTINGS),))
                return Reply(text, rows)
            case DeletionOutcome.DELETED:
                return Reply(voice.deletion_done())
            case DeletionOutcome.UNAVAILABLE:
                return Reply(voice.deletion_unavailable(), ((back(SETTINGS),),))
            case DeletionOutcome.NOT_REGISTERED:
                return None
