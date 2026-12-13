"""/start through the real aiogram dispatcher, with outbound Telegram calls captured."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import GetMe, SendMessage, TelegramMethod
from aiogram.methods.base import TelegramType
from aiogram.types import Chat, Message, MessageEntity, Update, User

from rankrise import bootstrap
from rankrise.chat.api import BuildInfo, build_dispatcher, run_polling
from rankrise.platform.config import get_settings

ADMIN_ID = 1001
STRANGER_ID = 2002
BUILD = BuildInfo(version="0.1.0", commit="a1b2c3d4e5")
SENT_AT = datetime(2026, 12, 13, tzinfo=UTC)


class RecordingSession(BaseSession):
    """Captures requests instead of calling api.telegram.org."""

    def __init__(self) -> None:
        super().__init__()
        self.requests: list[TelegramMethod[Any]] = []
        self.closed = False

    async def make_request(
        self,
        bot: Bot,
        method: TelegramMethod[TelegramType],
        timeout: int | None = None,  # noqa: ASYNC109  # aiogram's signature
    ) -> TelegramType:
        self.requests.append(method)
        result: object
        if isinstance(method, GetMe):
            result = User(id=42, is_bot=True, first_name="Rankrise", username="rankrise_dev_bot")
        else:
            assert isinstance(method, SendMessage)
            assert method.chat_id is not None
            result = Message(
                message_id=999,
                date=SENT_AT,
                chat=Chat(id=int(method.chat_id), type="private"),
                text=method.text,
            )
        return result  # type: ignore[return-value]

    async def stream_content(
        self,
        url: str,
        headers: dict[str, Any] | None = None,
        timeout: int = 30,  # noqa: ASYNC109  # aiogram's signature
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ) -> AsyncGenerator[bytes]:
        raise NotImplementedError
        yield b""

    async def close(self) -> None:
        self.closed = True


def text_update(user_id: int, first_name: str, text: str = "/start") -> Update:
    user = User(id=user_id, is_bot=False, first_name=first_name)
    entities = [MessageEntity(type="bot_command", offset=0, length=len(text))]
    message = Message(
        message_id=1,
        date=SENT_AT,
        chat=Chat(id=user_id, type="private"),
        from_user=user,
        text=text,
        entities=entities if text.startswith("/") else None,
    )
    return Update(update_id=1, message=message)


@pytest.fixture
def session() -> RecordingSession:
    return RecordingSession()


@pytest.fixture
def bot(session: RecordingSession) -> Bot:
    return Bot(token="42:TEST", session=session)


def sent_texts(session: RecordingSession) -> list[tuple[int | str | None, str]]:
    return [(m.chat_id, m.text) for m in session.requests if isinstance(m, SendMessage)]


async def test_admin_start_gets_system_online_with_build(
    bot: Bot, session: RecordingSession
) -> None:
    dispatcher = build_dispatcher(ADMIN_ID, BUILD)

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))

    [(chat_id, text)] = sent_texts(session)
    assert chat_id == ADMIN_ID
    assert "Signal acquired. Welcome, Purev." in text
    assert text.endswith("build 0.1.0 (a1b2c3d)")


async def test_stranger_gets_no_reply(bot: Bot, session: RecordingSession) -> None:
    dispatcher = build_dispatcher(ADMIN_ID, BUILD)

    await dispatcher.feed_update(bot, text_update(STRANGER_ID, "Eve"))

    assert sent_texts(session) == []


async def test_other_messages_are_ignored(bot: Bot, session: RecordingSession) -> None:
    dispatcher = build_dispatcher(ADMIN_ID, BUILD)

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", text="hello"))

    assert sent_texts(session) == []


async def test_run_polling_closes_the_session(
    monkeypatch: pytest.MonkeyPatch, session: RecordingSession
) -> None:
    dispatcher = build_dispatcher(ADMIN_ID, BUILD)
    polled: list[Bot] = []

    async def fake_start_polling(*bots: Bot, **_: object) -> None:
        polled.extend(bots)

    monkeypatch.setattr(dispatcher, "start_polling", fake_start_polling)
    monkeypatch.setattr(
        "rankrise.chat.adapters.telegram.bot.Bot", lambda token: Bot(token, session)
    )

    await run_polling("42:TEST", dispatcher)

    assert [type(m) for m in session.requests] == [GetMe]
    assert len(polled) == 1
    assert session.closed


@pytest.mark.usefixtures("bot_env")
async def test_bootstrap_wires_settings_into_the_bot(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    async def fake_run_polling(token: str, dispatcher: object) -> None:
        calls.append(token)

    monkeypatch.setattr(bootstrap, "run_polling", fake_run_polling)

    await bootstrap.run_bot(get_settings())

    assert calls == ["42:SECRET-TOKEN"]
