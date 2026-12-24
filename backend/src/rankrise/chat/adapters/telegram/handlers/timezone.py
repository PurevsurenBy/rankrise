from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from rankrise.chat.adapters.telegram.keyboard import inline_keyboard
from rankrise.chat.application.timezone import ACTION_PREFIX, TimezoneMenu
from rankrise.identity.api import PlatformAccount, Provider


async def on_timezone(message: Message, timezone_menu: TimezoneMenu) -> None:
    if message.from_user is None:
        return
    reply = await timezone_menu.open(PlatformAccount(Provider.TELEGRAM, str(message.from_user.id)))
    if reply is not None:
        await message.answer(reply.text, reply_markup=inline_keyboard(reply))


async def on_button(callback: CallbackQuery, timezone_menu: TimezoneMenu) -> None:
    account = PlatformAccount(Provider.TELEGRAM, str(callback.from_user.id))
    reply = await timezone_menu.press(account, callback.data or "")
    # Telegram gives no access to very old messages; those cannot be edited.
    if reply is not None and isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(reply.text, reply_markup=inline_keyboard(reply))
        except TelegramBadRequest as exc:
            # A double tap asks for the content the message already has.
            if "message is not modified" not in exc.message:
                raise
    await callback.answer()  # stops the loading indicator on the button


def build_router() -> Router:
    """A fresh router per dispatcher; aiogram routers attach to only one parent."""
    router = Router(name="timezone")
    router.message.register(on_timezone, Command("timezone"), F.chat.type == ChatType.PRIVATE)
    router.callback_query.register(on_button, F.data.startswith(ACTION_PREFIX))
    return router
