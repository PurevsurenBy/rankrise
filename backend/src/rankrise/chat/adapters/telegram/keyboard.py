from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from rankrise.chat.domain.reply import Reply


def inline_keyboard(reply: Reply) -> InlineKeyboardMarkup | None:
    if not reply.rows:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button.label, callback_data=button.action) for button in row]
            for row in reply.rows
        ]
    )
