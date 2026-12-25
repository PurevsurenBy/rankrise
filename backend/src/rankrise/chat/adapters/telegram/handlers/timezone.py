from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from rankrise.chat.adapters.telegram import replies
from rankrise.chat.application.timezone import ACTION_PREFIX, TimezoneMenu
from rankrise.identity.api import PlatformAccount, Provider


async def on_timezone(message: Message, timezone_menu: TimezoneMenu) -> None:
    if message.from_user is None:
        return
    account = PlatformAccount(Provider.TELEGRAM, str(message.from_user.id))
    await replies.send(message, await timezone_menu.open(account))


async def on_button(callback: CallbackQuery, timezone_menu: TimezoneMenu) -> None:
    account = PlatformAccount(Provider.TELEGRAM, str(callback.from_user.id))
    await replies.update(callback, await timezone_menu.press(account, callback.data or ""))


def build_router() -> Router:
    """A fresh router per dispatcher; aiogram routers attach to only one parent."""
    router = Router(name="timezone")
    router.message.register(on_timezone, Command("timezone"), F.chat.type == ChatType.PRIVATE)
    router.callback_query.register(on_button, F.data.startswith(ACTION_PREFIX))
    return router
