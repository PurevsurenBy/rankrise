from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from rankrise.chat.adapters.telegram import replies
from rankrise.chat.application.delete import DELETE_PREFIX, DeleteMenu
from rankrise.identity.api import PlatformAccount, Provider


async def on_delete(message: Message, delete_menu: DeleteMenu) -> None:
    if message.from_user is None:
        return
    account = PlatformAccount(Provider.TELEGRAM, str(message.from_user.id))
    await replies.send(message, await delete_menu.open(account))


async def on_button(callback: CallbackQuery, delete_menu: DeleteMenu) -> None:
    account = PlatformAccount(Provider.TELEGRAM, str(callback.from_user.id))
    await replies.update(callback, await delete_menu.press(account, callback.data or ""))


def build_router() -> Router:
    """A fresh router per dispatcher; aiogram routers attach to only one parent."""
    router = Router(name="delete")
    router.message.register(on_delete, Command("delete"), F.chat.type == ChatType.PRIVATE)
    router.callback_query.register(on_button, F.data.startswith(DELETE_PREFIX))
    return router
