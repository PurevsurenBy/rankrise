from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message, User

from rankrise.chat.adapters.telegram import replies
from rankrise.chat.application.quest import LOG_PREFIX, QuestMenu
from rankrise.chat.application.setup import LIMIT_PREFIX
from rankrise.identity.api import PlatformAccount, Provider


def _account(user: User) -> PlatformAccount:
    return PlatformAccount(Provider.TELEGRAM, str(user.id))


async def on_quest(message: Message, quest_menu: QuestMenu) -> None:
    if message.from_user is not None:
        await replies.send(message, await quest_menu.show(_account(message.from_user)))


async def on_limits(message: Message, quest_menu: QuestMenu) -> None:
    if message.from_user is not None:
        await replies.send(message, await quest_menu.open_limits(_account(message.from_user)))


async def on_limit_button(callback: CallbackQuery, quest_menu: QuestMenu) -> None:
    reply = await quest_menu.press_limit(_account(callback.from_user), callback.data or "")
    await replies.update(callback, reply)


async def on_task_button(callback: CallbackQuery, quest_menu: QuestMenu) -> None:
    reply = await quest_menu.press_task(_account(callback.from_user), callback.data or "")
    await replies.update(callback, reply)


def build_router() -> Router:
    """A fresh router per dispatcher; aiogram routers attach to only one parent."""
    router = Router(name="quest")
    router.message.register(on_quest, Command("quest"), F.chat.type == ChatType.PRIVATE)
    router.message.register(on_limits, Command("limits"), F.chat.type == ChatType.PRIVATE)
    router.callback_query.register(on_limit_button, F.data.startswith(LIMIT_PREFIX))
    router.callback_query.register(on_task_button, F.data.startswith(LOG_PREFIX))
    return router
