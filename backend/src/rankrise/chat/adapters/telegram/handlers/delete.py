from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from rankrise.chat.application.delete import DeleteCommand
from rankrise.identity.api import PlatformAccount, Provider


async def on_delete(
    message: Message, command: CommandObject, delete_command: DeleteCommand
) -> None:
    if message.from_user is None:
        return
    account = PlatformAccount(Provider.TELEGRAM, str(message.from_user.id))
    reply = await delete_command(account, command.args)
    if reply is not None:
        await message.answer(reply)


def build_router() -> Router:
    """A fresh router per dispatcher; aiogram routers attach to only one parent."""
    router = Router(name="delete")
    router.message.register(on_delete, Command("delete"), F.chat.type == ChatType.PRIVATE)
    return router
