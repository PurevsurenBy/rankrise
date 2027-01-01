from aiogram import F, Router
from aiogram.types import CallbackQuery

from rankrise.chat.adapters.telegram import replies
from rankrise.chat.application.equipment import EquipmentMenu
from rankrise.chat.application.setup import EQUIPMENT_PREFIX
from rankrise.identity.api import PlatformAccount, Provider


async def on_button(callback: CallbackQuery, equipment_menu: EquipmentMenu) -> None:
    account = PlatformAccount(Provider.TELEGRAM, str(callback.from_user.id))
    await replies.update(callback, await equipment_menu.press(account, callback.data or ""))


def build_router() -> Router:
    """A fresh router per dispatcher; aiogram routers attach to only one parent."""
    router = Router(name="equipment")
    router.callback_query.register(on_button, F.data.startswith(EQUIPMENT_PREFIX))
    return router
