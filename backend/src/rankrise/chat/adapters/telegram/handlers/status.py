from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from rankrise.chat.adapters.telegram import replies
from rankrise.chat.application.quest import STATUS_ACTION
from rankrise.chat.application.status import StatusMenu
from rankrise.identity.api import PlatformAccount, Provider


async def on_status(message: Message, status_menu: StatusMenu) -> None:
    if message.from_user is None:
        return
    account = PlatformAccount(Provider.TELEGRAM, str(message.from_user.id))
    await replies.send(message, await status_menu.show(account))


async def on_button(callback: CallbackQuery, status_menu: StatusMenu) -> None:
    account = PlatformAccount(Provider.TELEGRAM, str(callback.from_user.id))
    await replies.update(callback, await status_menu.show(account))


def build_router() -> Router:
    """A fresh router per dispatcher; aiogram routers attach to only one parent."""
    router = Router(name="status")
    router.message.register(on_status, Command("status"), F.chat.type == ChatType.PRIVATE)
    router.callback_query.register(on_button, F.data == STATUS_ACTION)
    return router
