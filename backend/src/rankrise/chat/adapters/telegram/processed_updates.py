"""Handles each Telegram update once, even if Telegram delivers it again."""

from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any, Protocol

import structlog
from aiogram import BaseMiddleware, Bot
from aiogram.types import TelegramObject, Update
from procrastinate import Blueprint
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.chat.adapters.telegram.orm import ProcessedUpdateRow
from rankrise.platform.clock import Clock

log = structlog.get_logger(__name__)

RETENTION = timedelta(days=7)  # docs/data-retention.md; Telegram itself keeps updates for 24 hours


class UpdateLog(Protocol):
    async def claim(self, bot_id: int, update_id: int) -> bool:
        """Record the update. False if it was recorded before."""
        ...


class SqlUpdateLog:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession], clock: Clock) -> None:
        self._session_factory = session_factory
        self._clock = clock

    async def claim(self, bot_id: int, update_id: int) -> bool:
        async with self._session_factory() as session, session.begin():
            claimed = await session.scalar(
                insert(ProcessedUpdateRow)
                .values(bot_id=bot_id, update_id=update_id, processed_at=self._clock.now())
                .on_conflict_do_nothing()
                .returning(ProcessedUpdateRow.update_id)
            )
        return claimed is not None

    async def purge(self) -> None:
        """Forget updates older than the retention period."""
        async with self._session_factory() as session, session.begin():
            await session.execute(
                delete(ProcessedUpdateRow).where(
                    ProcessedUpdateRow.processed_at < self._clock.now() - RETENTION
                )
            )


class SkipDuplicatesMiddleware(BaseMiddleware):
    """Claims an update before handling it, so a crash can lose one but never repeat it."""

    def __init__(self, update_log: UpdateLog) -> None:
        self._update_log = update_log

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        bot = data["bot"]
        if (
            isinstance(event, Update)
            and isinstance(bot, Bot)
            and not await self._update_log.claim(bot.id, event.update_id)
        ):
            log.info("telegram.duplicate_update", update_id=event.update_id)
            return None
        return await handler(event, data)


def build_cleanup_blueprint(purge: Callable[[], Awaitable[None]]) -> Blueprint:
    """A fresh blueprint per job app: registering one renames its tasks in place."""

    async def cleanup(timestamp: int) -> None:
        await purge()
        log.info("processed_updates.purged", scheduled_at=timestamp)

    blueprint = Blueprint()
    task = blueprint.task(name="purge_processed_updates", queue="default")(cleanup)
    blueprint.periodic(cron="30 3 * * *")(task)  # 03:30 UTC, after the backup
    return blueprint
