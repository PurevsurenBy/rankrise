from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from rankrise.chat.adapters.telegram import replies
from rankrise.chat.application.rest import PREFIX, RestMenu
from rankrise.identity.api import PlatformAccount, Provider


async def on_rest(message: Message, rest_menu: RestMenu) -> None:
    if message.from_user is None:
        return
    account = PlatformAccount(Provider.TELEGRAM, str(message.from_user.id))
    await replies.send(message, await rest_menu.press(account))


async def on_button(callback: CallbackQuery, rest_menu: RestMenu) -> None:
    account = PlatformAccount(Provider.TELEGRAM, str(callback.from_user.id))
    await replies.update(callback, await rest_menu.press(account, callback.data or ""))


def build_router() -> Router:
    """A fresh router per dispatcher; aiogram routers attach to only one parent."""
    router = Router(name="rest")
    router.message.register(on_rest, Command("rest"), F.chat.type == ChatType.PRIVATE)
    router.callback_query.register(on_button, F.data.startswith(PREFIX))
    return router
