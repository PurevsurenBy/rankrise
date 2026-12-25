"""Sends platform-neutral replies as Telegram messages with inline buttons."""

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from rankrise.chat.domain.reply import Reply


def _inline_keyboard(reply: Reply) -> InlineKeyboardMarkup | None:
    if not reply.rows:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button.label, callback_data=button.action) for button in row]
            for row in reply.rows
        ]
    )


async def send(message: Message, reply: Reply | None) -> None:
    """Answer a message, or stay silent without a reply."""
    if reply is not None:
        await message.answer(reply.text, reply_markup=_inline_keyboard(reply))


async def update(callback: CallbackQuery, reply: Reply | None) -> None:
    """Replace the message whose button was pressed, or leave it without a reply."""
    # Telegram gives no access to very old messages; those cannot be edited.
    if reply is not None and isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(reply.text, reply_markup=_inline_keyboard(reply))
        except TelegramBadRequest as exc:
            # A double tap asks for the content the message already has.
            if "message is not modified" not in exc.message:
                raise
    await callback.answer()  # stops the loading indicator on the button
