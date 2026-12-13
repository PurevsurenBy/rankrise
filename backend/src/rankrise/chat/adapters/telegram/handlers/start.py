from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import Message

from rankrise.chat.domain import voice


def build_router(admin_id: int, build: voice.BuildInfo) -> Router:
    """/start answers the admin only. Everyone else gets no reply until invites exist."""

    async def on_start(message: Message) -> None:
        sender = message.from_user
        name = (sender.first_name if sender else None) or "Player"
        await message.answer(voice.system_online(name, build))

    router = Router(name="start")
    router.message.register(on_start, CommandStart(), F.from_user.id == admin_id)
    return router
