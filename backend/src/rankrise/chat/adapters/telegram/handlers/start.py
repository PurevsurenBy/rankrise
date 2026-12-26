from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import Message

from rankrise.chat.adapters.telegram import replies
from rankrise.chat.application.start import StartCommand
from rankrise.identity.api import PlatformAccount, Provider


async def on_start(message: Message, command: CommandObject, start_command: StartCommand) -> None:
    sender = message.from_user
    if sender is None:  # channel posts have no sender
        return
    account = PlatformAccount(Provider.TELEGRAM, str(sender.id))
    display_name = sender.first_name or sender.username or "Player"
    # Opening an invite link sends `/start <code>`.
    await replies.send(message, await start_command(account, display_name, command.args or None))


def build_router() -> Router:
    """A fresh router per dispatcher; aiogram routers attach to only one parent."""
    router = Router(name="start")
    router.message.register(on_start, CommandStart(), F.chat.type == ChatType.PRIVATE)
    return router
