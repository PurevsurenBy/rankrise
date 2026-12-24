"""Fake Telegram for tests: captures outbound calls instead of calling api.telegram.org."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import GetMe, SendMessage, TelegramMethod
from aiogram.methods.base import TelegramType
from aiogram.types import Chat, Message, MessageEntity, Update, User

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


def text_update(
    user_id: int, first_name: str, text: str = "/start", chat_type: str = "private"
) -> Update:
    user = User(id=user_id, is_bot=False, first_name=first_name)
    entities = [MessageEntity(type="bot_command", offset=0, length=len(text.split()[0]))]
    message = Message(
        message_id=1,
        date=SENT_AT,
        chat=Chat(id=user_id, type=chat_type),
        from_user=user,
        text=text,
        entities=entities if text.startswith("/") else None,
    )
    return Update(update_id=1, message=message)


def sent_texts(session: RecordingSession) -> list[tuple[int | str | None, str]]:
    return [(m.chat_id, m.text) for m in session.requests if isinstance(m, SendMessage)]


@pytest.fixture
def session() -> RecordingSession:
    return RecordingSession()


@pytest.fixture
def bot(session: RecordingSession) -> Bot:
    return Bot(token="42:TEST", session=session)
