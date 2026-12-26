"""Messages the worker sends on its own, rather than in answer to a player."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import date

import structlog
from aiogram.exceptions import TelegramForbiddenError
from procrastinate import Blueprint
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.chat.adapters.telegram import replies
from rankrise.chat.adapters.telegram.bot import create_bot
from rankrise.chat.adapters.telegram.orm import SentReminderRow
from rankrise.chat.domain.reply import Reply
from rankrise.identity.api import PlatformAccount

log = structlog.get_logger(__name__)


class SqlSentReminders:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def claim(self, user_id: int, day: date) -> bool:
        async with self._session_factory() as session, session.begin():
            claimed = await session.scalar(
                insert(SentReminderRow)
                .values(user_id=user_id, day=day)
                .on_conflict_do_nothing()
                .returning(SentReminderRow.user_id)
            )
        return claimed is not None

    async def release(self, user_id: int, day: date) -> None:
        async with self._session_factory() as session, session.begin():
            await session.execute(
                delete(SentReminderRow).where(
                    SentReminderRow.user_id == user_id, SentReminderRow.day == day
                )
            )


@asynccontextmanager
async def telegram_sender(
    token: str,
) -> AsyncIterator[Callable[[PlatformAccount, Reply], Awaitable[None]]]:
    """Sends to players without polling, so the bot process keeps receiving the updates."""
    bot = create_bot(token)

    async def send(account: PlatformAccount, reply: Reply) -> None:
        try:
            # In a private chat, the chat ID is the player's Telegram user ID.
            await replies.send_to(bot, int(account.external_id), reply)
        except TelegramForbiddenError:
            log.info("telegram.player_blocked_the_bot")  # trying again would not help

    try:
        yield send
    finally:
        await bot.session.close()


def build_reminder_blueprint(send_reminders: Callable[[], Awaitable[None]]) -> Blueprint:
    """A fresh blueprint per job app: registering one renames its tasks in place."""

    async def run(timestamp: int) -> None:
        await send_reminders()

    blueprint = Blueprint()
    task = blueprint.task(name="penalties", queue="default", lock="reminders:penalties")(run)
    # Every quarter of an hour, like the end-of-day job, and a minute after it.
    blueprint.periodic(cron="2,17,32,47 * * * *")(task)
    return blueprint
