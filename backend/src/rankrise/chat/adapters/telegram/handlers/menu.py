from aiogram import F, Router
from aiogram.types import CallbackQuery

from rankrise.chat.adapters.telegram import replies
from rankrise.chat.application.menu import MainMenu
from rankrise.chat.application.navigation import MAIN, SETTINGS
from rankrise.chat.application.settings import SettingsMenu
from rankrise.identity.api import PlatformAccount, Provider


async def on_main(callback: CallbackQuery, main_menu: MainMenu) -> None:
    account = PlatformAccount(Provider.TELEGRAM, str(callback.from_user.id))
    await replies.update(callback, await main_menu.show(account))


async def on_settings(callback: CallbackQuery, settings_menu: SettingsMenu) -> None:
    account = PlatformAccount(Provider.TELEGRAM, str(callback.from_user.id))
    await replies.update(callback, await settings_menu.show(account))


def build_router() -> Router:
    """A fresh router per dispatcher; aiogram routers attach to only one parent."""
    router = Router(name="menu")
    router.callback_query.register(on_main, F.data == MAIN)
    router.callback_query.register(on_settings, F.data == SETTINGS)
    return router
