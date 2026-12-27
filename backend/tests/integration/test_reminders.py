"""The morning message about a Penalty Quest, with a real database and a fake Telegram."""

from datetime import UTC, date, datetime, timedelta

import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramNetworkError
from aiogram.methods import SendMessage
from pydantic import SecretStr
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from rankrise import bootstrap
from rankrise.game.api import TaskResult, build_rest, build_scores
from rankrise.identity.adapters.orm import IdentityRow, UserRow
from rankrise.platform import db
from rankrise.platform.clock import FakeClock
from rankrise.platform.config import Settings
from rankrise.quests.adapters.repository import SqlPenaltyRepository
from rankrise.quests.api import build_assigned_tasks, build_penalty_quests
from rankrise.quests.domain.penalty import Penalty
from tests.telegram_fakes import RecordingSession, buttons, visible

TODAY = date(2026, 12, 25)
Sessions = async_sessionmaker[AsyncSession]


@pytest.fixture
async def sessions(engine: AsyncEngine) -> Sessions:
    sessions = db.create_session_factory(engine)
    async with sessions() as session, session.begin():
        # Players of other tests would get messages too.
        await session.execute(update(UserRow).values(timezone_confirmed=False))
    return sessions


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch, session: RecordingSession) -> FakeClock:
    """09:30 in Berlin, for the job as well. Messages end up in `session`."""
    clock = FakeClock(datetime(2026, 12, 25, 8, 30, tzinfo=UTC))

    async def build_clock(*_: object) -> FakeClock:
        return clock

    monkeypatch.setattr(bootstrap, "build_clock", build_clock)
    monkeypatch.setattr(
        "rankrise.chat.adapters.telegram.reminders.create_bot",
        lambda token: Bot(token, session=session),
    )
    return clock


@pytest.fixture
def with_token(settings: Settings) -> Settings:
    return settings.model_copy(update={"telegram_bot_token": SecretStr("42:TEST")})


async def penalised_player(sessions: Sessions, telegram_id: int) -> int:
    async with sessions() as session, session.begin():
        now = datetime(2026, 12, 20, tzinfo=UTC)
        user = UserRow(
            display_name="Test",
            timezone="Europe/Berlin",
            timezone_confirmed=True,
            created_at=now,
        )
        session.add(user)
        await session.flush()
        for provider in ("telegram", "discord"):
            session.add(
                IdentityRow(
                    user_id=user.id,
                    provider=provider,
                    external_id=str(telegram_id),
                    created_at=now,
                )
            )
    await build_assigned_tasks(sessions, build_scores(sessions)).exclude(user.id, ())
    await SqlPenaltyRepository(sessions).issue(user.id, TODAY, Penalty("push_ups", 20))
    return user.id


def sent_to(session: RecordingSession) -> list[int | str | None]:
    return [m.chat_id for m in session.requests if isinstance(m, SendMessage)]


async def test_one_message_a_day_and_none_at_night(
    with_token: Settings, sessions: Sessions, clock: FakeClock, session: RecordingSession
) -> None:
    player = await penalised_player(sessions, 970001)
    tomorrow = TODAY + timedelta(days=1)
    await SqlPenaltyRepository(sessions).issue(player, tomorrow, Penalty("push_ups", 20))
    await build_scores(sessions).take_penalty_xp(player, TODAY)

    clock.advance(timedelta(hours=13))  # 22:30 in Berlin
    await bootstrap.send_reminders(with_token)
    clock.advance(timedelta(hours=8))  # 06:30 the next day
    await bootstrap.send_reminders(with_token)
    assert sent_to(session) == []

    clock.advance(timedelta(minutes=32))  # 07:02
    for _ in range(2):
        await bootstrap.send_reminders(with_token)
    [message] = session.requests
    assert isinstance(message, SendMessage)
    assert message.chat_id == 970001
    text = visible(message.text)
    assert "Yesterday's quest was not cleared." in text
    assert "Push-ups · 20" in text
    assert "removed" not in text  # there was no XP to lose
    assert buttons(message) == {"Open Penalty Quest": "penalty:open"}
    assert session.closed


async def test_the_message_names_the_xp_lost_yesterday(
    with_token: Settings, sessions: Sessions, clock: FakeClock, session: RecordingSession
) -> None:
    player, scores = await penalised_player(sessions, 970002), build_scores(sessions)
    yesterday = TODAY - timedelta(days=1)
    await scores.settle(player, yesterday, [TaskResult("walk", "vitality", 10, 20)])
    await scores.take_penalty_xp(player, yesterday)
    await bootstrap.send_reminders(with_token)
    [message] = session.requests
    assert isinstance(message, SendMessage)
    assert "Penalty Quest failed yesterday. 15 XP removed." in visible(message.text)


async def test_nothing_is_sent_without_a_reason(
    settings: Settings,
    with_token: Settings,
    sessions: Sessions,
    clock: FakeClock,
    session: RecordingSession,
) -> None:
    cleared, resting = [await penalised_player(sessions, 970010 + n) for n in range(2)]
    assert await build_penalty_quests(sessions, build_scores(sessions)).record(cleared, TODAY, 20)
    await build_rest(sessions).use_shield(resting, TODAY)
    await bootstrap.send_reminders(with_token)
    assert session.requests == []

    await build_rest(sessions).take_back_shield(resting, TODAY)
    await bootstrap.send_reminders(settings)  # without a token
    assert session.requests == []
    await bootstrap.send_reminders(with_token)
    assert sent_to(session) == [970011]


async def test_a_failure_is_tried_again_but_a_blocked_bot_is_not(
    with_token: Settings,
    sessions: Sessions,
    clock: FakeClock,
    session: RecordingSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for telegram_id in (970021, 970022, 970023):
        await penalised_player(sessions, telegram_id)
    tried: list[int] = []
    working = Bot.send_message

    async def send_message(self: Bot, chat_id: int, text: str, **options: object) -> None:
        tried.append(chat_id)
        method = SendMessage(chat_id=chat_id, text=text)
        if chat_id == 970021:
            raise TelegramForbiddenError(method, "Forbidden: bot was blocked by the user")
        if chat_id == 970022 and tried.count(970022) == 1:
            raise TelegramNetworkError(method, "timeout")
        await working(self, chat_id, text)

    monkeypatch.setattr(Bot, "send_message", send_message)
    for _ in range(3):
        await bootstrap.send_reminders(with_token)
    assert sorted(tried) == [970021, 970022, 970022, 970023]
    assert sorted(map(str, sent_to(session))) == ["970022", "970023"]
