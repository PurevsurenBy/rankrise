"""/start through the real aiogram dispatcher, with outbound Telegram calls captured."""

import pytest
from aiogram import Bot
from aiogram.methods import GetMe

from rankrise.chat.api import BuildInfo, StartCommand, build_dispatcher, run_polling
from rankrise.identity.api import (
    PlatformAccount,
    Player,
    Provider,
    RegistrationOutcome,
    RegistrationResult,
)
from tests.telegram_fakes import RecordingSession, sent_texts, text_update

ADMIN_ID = 1001
STRANGER_ID = 2002
BUILD = BuildInfo(version="0.1.0", commit="a1b2c3d4e5")


class FakeRegister:
    """Admin-only registration, remembered across calls."""

    def __init__(self) -> None:
        self.players: dict[PlatformAccount, Player] = {}
        self.calls: list[tuple[PlatformAccount, str]] = []

    async def __call__(self, account: PlatformAccount, display_name: str) -> RegistrationResult:
        self.calls.append((account, display_name))
        if account in self.players:
            return RegistrationResult(RegistrationOutcome.RETURNING, self.players[account])
        if account != PlatformAccount(Provider.TELEGRAM, str(ADMIN_ID)):
            return RegistrationResult(RegistrationOutcome.NOT_INVITED, None)
        player = Player(len(self.players) + 1, display_name, "UTC")
        self.players[account] = player
        return RegistrationResult(RegistrationOutcome.REGISTERED, player)


async def test_admin_start_registers_and_greets_with_build(
    bot: Bot, session: RecordingSession
) -> None:
    register = FakeRegister()
    dispatcher = build_dispatcher(StartCommand(register, BUILD))

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))

    assert register.calls == [(PlatformAccount(Provider.TELEGRAM, str(ADMIN_ID)), "Purev")]
    [(chat_id, text)] = sent_texts(session)
    assert chat_id == ADMIN_ID
    assert "Signal acquired. Player registered: Purev." in text
    assert text.endswith("build 0.1.0 (a1b2c3d)")


async def test_second_start_welcomes_back(bot: Bot, session: RecordingSession) -> None:
    register = FakeRegister()
    dispatcher = build_dispatcher(StartCommand(register, BUILD))

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))

    assert len(register.players) == 1
    assert "Signal reacquired. Welcome back, Purev." in sent_texts(session)[-1][1]


async def test_stranger_gets_no_reply(bot: Bot, session: RecordingSession) -> None:
    register = FakeRegister()
    dispatcher = build_dispatcher(StartCommand(register, BUILD))

    await dispatcher.feed_update(bot, text_update(STRANGER_ID, "Eve"))

    assert register.players == {}
    assert sent_texts(session) == []


async def test_other_messages_are_ignored(bot: Bot, session: RecordingSession) -> None:
    register = FakeRegister()
    dispatcher = build_dispatcher(StartCommand(register, BUILD))

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", text="hello"))

    assert register.calls == []
    assert sent_texts(session) == []


async def test_run_polling_closes_the_session(
    monkeypatch: pytest.MonkeyPatch, session: RecordingSession
) -> None:
    dispatcher = build_dispatcher(StartCommand(FakeRegister(), BUILD))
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


async def test_before_update_hook_runs_for_each_update(bot: Bot) -> None:
    calls: list[str] = []

    async def hook() -> None:
        calls.append("tick")

    dispatcher = build_dispatcher(StartCommand(FakeRegister(), BUILD), before_update=hook)
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", text="hello"))

    assert calls == ["tick", "tick"]
