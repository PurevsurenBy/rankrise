from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import structlog
from aiogram import BaseMiddleware, Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatType, ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, TelegramObject

from rankrise.chat.adapters.telegram.handlers import (
    delete,
    equipment,
    fitness,
    invite,
    menu,
    penalty,
    quest,
    rest,
    start,
    status,
    timezone,
)
from rankrise.chat.adapters.telegram.processed_updates import SkipDuplicatesMiddleware, UpdateLog
from rankrise.chat.application.delete import DeleteMenu
from rankrise.chat.application.equipment import EquipmentMenu
from rankrise.chat.application.fitness import FitnessMenu
from rankrise.chat.application.invite import InviteMenu
from rankrise.chat.application.menu import MainMenu
from rankrise.chat.application.penalty import PenaltyMenu
from rankrise.chat.application.quest import QuestMenu
from rankrise.chat.application.rest import RestMenu
from rankrise.chat.application.settings import SettingsMenu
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


class AnswerButtonsMiddleware(BaseMiddleware):
    """Answers every button press before handling it, which stops its loading indicator."""

    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        if isinstance(event, CallbackQuery):
            try:
                await event.answer()
            except TelegramAPIError as exc:
                # Telegram refuses answers to old presses, e.g. after downtime. They still count.
                log.warning("telegram.button_not_answered", error=exc.message)
        return await handler(event, data)


@dataclass(frozen=True, slots=True)
class Commands:
    start: StartCommand
    main: MainMenu
    settings: SettingsMenu
    invite: InviteMenu
    delete: DeleteMenu
    timezone: TimezoneMenu
    equipment: EquipmentMenu
    fitness: FitnessMenu
    quest: QuestMenu
    penalty: PenaltyMenu
    status: StatusMenu
    rest: RestMenu


def build_dispatcher(
    commands: Commands, update_log: UpdateLog, before_update: BeforeUpdate | None = None
) -> Dispatcher:
    """Dispatcher with every handler wired. Dependencies reach handlers as keyword arguments."""
    dispatcher = Dispatcher(
        start_command=commands.start,
        main_menu=commands.main,
        settings_menu=commands.settings,
        invite_menu=commands.invite,
        delete_menu=commands.delete,
        timezone_menu=commands.timezone,
        equipment_menu=commands.equipment,
        fitness_menu=commands.fitness,
        quest_menu=commands.quest,
        penalty_menu=commands.penalty,
        status_menu=commands.status,
        rest_menu=commands.rest,
    )
    dispatcher.include_routers(
        start.build_router(),
        menu.build_router(),
        invite.build_router(),
        delete.build_router(),
        timezone.build_router(),
        equipment.build_router(),
        fitness.build_router(),
        quest.build_router(),
        penalty.build_router(),
        status.build_router(),
        rest.build_router(),
    )
    if before_update is not None:
        dispatcher.update.outer_middleware(BeforeUpdateMiddleware(before_update))
    dispatcher.update.outer_middleware(SkipDuplicatesMiddleware(update_log))
    # Menus show personal data and invite codes, so their buttons are dead in groups.
    dispatcher.callback_query.filter(F.message.chat.type == ChatType.PRIVATE)
    dispatcher.callback_query.outer_middleware(AnswerButtonsMiddleware())
    return dispatcher


def create_bot(token: str) -> Bot:
    return Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


async def run_polling(token: str, dispatcher: Dispatcher) -> None:
    """Long polling until SIGINT or SIGTERM."""
    bot = create_bot(token)
    try:
        me = await bot.get_me()
        log.info("telegram.polling", username=me.username)
        await dispatcher.start_polling(bot, handle_signals=True)
    finally:
        await bot.session.close()
