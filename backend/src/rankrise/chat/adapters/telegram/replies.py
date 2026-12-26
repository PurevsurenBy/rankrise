"""Sends platform-neutral replies as Telegram messages with inline buttons."""

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from rankrise.chat.domain.reply import Reply

NOT_MODIFIED = "message is not modified"
NOT_EDITABLE = ("message can't be edited", "message to edit not found")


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


async def send_to(bot: Bot, chat_id: int, reply: Reply) -> None:
    """Write to a player who has not just written to the bot."""
    await bot.send_message(chat_id, reply.text, reply_markup=_inline_keyboard(reply))


async def update(callback: CallbackQuery, reply: Reply | None) -> None:
    """Replace the message whose button was pressed, or leave it without a reply."""
    message = callback.message
    if reply is None or message is None:
        return
    keyboard = _inline_keyboard(reply)
    if isinstance(message, Message):
        try:
            await message.edit_text(reply.text, reply_markup=keyboard)
        except TelegramBadRequest as exc:
            # A double tap asks for the content the message already has.
            if NOT_MODIFIED in exc.message:
                return
            if not any(reason in exc.message for reason in NOT_EDITABLE):
                raise
        else:
            return
    # Telegram gives no access to very old messages, so the menu continues in a new one.
    await message.answer(reply.text, reply_markup=keyboard)
