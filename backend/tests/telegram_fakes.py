"""Fake Telegram for tests: captures outbound calls instead of calling api.telegram.org."""

import re
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from html.parser import HTMLParser
from itertools import count
from typing import Any

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import (
    AnswerCallbackQuery,
    EditMessageText,
    GetMe,
    SendMessage,
    TelegramMethod,
)
from aiogram.methods.base import TelegramType
from aiogram.types import (
    CallbackQuery,
    Chat,
    InaccessibleMessage,
    InlineKeyboardMarkup,
    Message,
    MessageEntity,
    Update,
    User,
)

from rankrise.chat.domain.reply import MAX_PER_ROW, MAX_ROWS

_update_ids = count(1)  # Telegram never reuses an update ID

SENT_AT = datetime(2026, 12, 13, tzinfo=UTC)


class _VisibleText(HTMLParser):
    """What a player reads. Refuses markup that Telegram would refuse or the bot may not use."""

    def __init__(self) -> None:
        super().__init__()
        self.text = ""
        self.open: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        assert tag in {"b", "i", "blockquote"}, f"unexpected <{tag}>"
        assert not attrs
        self.open.append(tag)

    def handle_endtag(self, tag: str) -> None:
        assert self.open, f"unexpected </{tag}>"
        assert self.open.pop() == tag

    def handle_data(self, data: str) -> None:
        self.text += data


def visible(html: str | None) -> str:
    html = html or ""
    # HTMLParser reads a stray "<" as text, but Telegram refuses it.
    assert "<" not in re.sub(r"</?[a-z]+>", "", html), f"unescaped < in {html!r}"
    parser = _VisibleText()
    parser.feed(html)
    parser.close()
    assert not parser.open, f"unclosed {parser.open}"
    return parser.text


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
        if isinstance(method, SendMessage | EditMessageText):
            visible(method.text)
            markup = method.reply_markup
            if isinstance(markup, InlineKeyboardMarkup):
                assert len(markup.inline_keyboard) <= MAX_ROWS
                assert max(len(row) for row in markup.inline_keyboard) <= MAX_PER_ROW
                # Telegram refuses longer button data.
                data = [b.callback_data or "" for row in markup.inline_keyboard for b in row]
                assert max(len(text.encode()) for text in data) <= 64
        result: object
        if isinstance(method, GetMe):
            result = User(id=42, is_bot=True, first_name="Rankrise", username="rankrise_dev_bot")
        elif isinstance(method, AnswerCallbackQuery | EditMessageText):
            result = True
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
    return Update(update_id=next(_update_ids), message=message)


def button_update(
    user_id: int, action: str, *, accessible: bool = True, chat_type: str = "private"
) -> Update:
    """A tap on an inline button below one of the bot's messages, or one too old to edit."""
    chat = Chat(id=user_id, type=chat_type)
    message = (
        Message(message_id=999, date=SENT_AT, chat=chat)
        if accessible
        else InaccessibleMessage(message_id=999, chat=chat)
    )
    user = User(id=user_id, is_bot=False, first_name="Test")
    callback = CallbackQuery(
        id="1", from_user=user, chat_instance="1", message=message, data=action
    )
    return Update(update_id=next(_update_ids), callback_query=callback)


def buttons(method: SendMessage | EditMessageText) -> dict[str, str]:
    """Label to action of every inline button on an outgoing message."""
    markup = method.reply_markup
    if markup is None:
        return {}
    assert isinstance(markup, InlineKeyboardMarkup)
    return {b.text: b.callback_data or "" for row in markup.inline_keyboard for b in row}


def sent_texts(session: RecordingSession) -> list[tuple[int | str | None, str]]:
    return [(m.chat_id, visible(m.text)) for m in session.requests if isinstance(m, SendMessage)]


@pytest.fixture
def session() -> RecordingSession:
    return RecordingSession()


@pytest.fixture
def bot(session: RecordingSession) -> Bot:
    return Bot(token="42:TEST", session=session)
