from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import structlog
from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.types import TelegramObject

from rankrise.chat.adapters.telegram.handlers import (
    delete,
    invite,
    quest,
    start,
    status,
    timezone,
)
from rankrise.chat.adapters.telegram.processed_updates import SkipDuplicatesMiddleware, UpdateLog
from rankrise.chat.application.delete import DeleteCommand
from rankrise.chat.application.invite import InviteCommand
from rankrise.chat.application.quest import QuestMenu
from rankrise.chat.application.start import StartCommand
from rankrise.chat.application.status import StatusMenu
from rankrise.chat.application.timezone import TimezoneMenu

log = structlog.get_logger(__name__)

BeforeUpdate = Callable[[], Awaitable[None]]
Handler = Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]]


class BeforeUpdateMiddleware(BaseMiddleware):
    """Runs a hook before every update, e.g. to refresh the dev clock."""

    def __init__(self, hook: BeforeUpdate) -> None:
        self._hook = hook

    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        await self._hook()
        return await handler(event, data)


@dataclass(frozen=True, slots=True)
class Commands:
    start: StartCommand
    invite: InviteCommand
    delete: DeleteCommand
    timezone: TimezoneMenu
    quest: QuestMenu
    status: StatusMenu


def build_dispatcher(
    commands: Commands, update_log: UpdateLog, before_update: BeforeUpdate | None = None
) -> Dispatcher:
    """Dispatcher with every handler wired. Dependencies reach handlers as keyword arguments."""
    dispatcher = Dispatcher(
        start_command=commands.start,
        invite_command=commands.invite,
        delete_command=commands.delete,
        timezone_menu=commands.timezone,
        quest_menu=commands.quest,
        status_menu=commands.status,
    )
    dispatcher.include_routers(
        start.build_router(),
        invite.build_router(),
        delete.build_router(),
        timezone.build_router(),
        quest.build_router(),
        status.build_router(),
    )
    if before_update is not None:
        dispatcher.update.outer_middleware(BeforeUpdateMiddleware(before_update))
    dispatcher.update.outer_middleware(SkipDuplicatesMiddleware(update_log))
    return dispatcher


async def run_polling(token: str, dispatcher: Dispatcher) -> None:
    """Long polling until SIGINT or SIGTERM."""
    bot = Bot(token=token)
    try:
        me = await bot.get_me()
        log.info("telegram.polling", username=me.username)
        await dispatcher.start_polling(bot, handle_signals=True)
    finally:
        await bot.session.close()
