"""/start end to end: the real bootstrap wiring and Postgres, with Telegram faked."""

import pytest
from aiogram import Bot, Dispatcher
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise import bootstrap
from rankrise.identity.adapters.orm import IdentityRow
from rankrise.platform.config import get_settings
from tests.telegram_fakes import RecordingSession, sent_texts, text_update

ADMIN_ID = 880001


async def test_admin_is_registered_once_and_remembered(
    monkeypatch: pytest.MonkeyPatch,
    bot: Bot,
    session: RecordingSession,
    engine: AsyncEngine,
) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "42:TEST")
    monkeypatch.setenv("ADMIN_TELEGRAM_USER_ID", str(ADMIN_ID))
    get_settings.cache_clear()

    async def feed_updates(token: str, dispatcher: Dispatcher) -> None:
        """Stands in for long polling: deliver three updates, then stop."""
        await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
        await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
        await dispatcher.feed_update(bot, text_update(880002, "Eve"))

    monkeypatch.setattr(bootstrap, "run_polling", feed_updates)

    await bootstrap.run_bot(get_settings())

    replies = sent_texts(session)
    assert [chat_id for chat_id, _ in replies] == [ADMIN_ID, ADMIN_ID]
    assert "Player registered: Purev." in replies[0][1]
    assert "Welcome back, Purev." in replies[1][1]
    async with engine.connect() as connection:
        identities = await connection.scalar(
            select(func.count()).where(IdentityRow.external_id.in_([str(ADMIN_ID), "880002"]))
        )
    assert identities == 1
