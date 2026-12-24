"""Commands through the real dispatcher, outbound calls captured."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest
from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import AnswerCallbackQuery, EditMessageText, GetMe, SendMessage
from aiogram.types import Message

from rankrise.chat.adapters.telegram.bot import BeforeUpdate
from rankrise.chat.api import (
    BuildInfo,
    Commands,
    DeleteCommand,
    InviteCommand,
    StartCommand,
    TimezoneMenu,
    build_dispatcher,
    run_polling,
)
from rankrise.identity.api import (
    DeletionOutcome,
    Invite,
    PlatformAccount,
    Player,
    Provider,
    RegistrationOutcome,
    RegistrationResult,
)
from rankrise.platform.clock import FakeClock
from tests.telegram_fakes import (
    RecordingSession,
    button_update,
    buttons,
    sent_texts,
    text_update,
)

NOW = datetime(2026, 12, 25, 12, 5, tzinfo=UTC)
ADMIN_ID = 1001
STRANGER_ID = 2002
ADMIN = PlatformAccount(Provider.TELEGRAM, str(ADMIN_ID))
BUILD = BuildInfo(version="0.1.0", commit="a1b2c3d4e5")


class FakeRegister:
    """Admins and holders of the code "good" may register; remembered across calls."""

    def __init__(self) -> None:
        self.players: dict[PlatformAccount, Player] = {}
        self.calls: list[tuple[PlatformAccount, str]] = []

    async def __call__(
        self, account: PlatformAccount, display_name: str, invite_code: str | None = None
    ) -> RegistrationResult:
        self.calls.append((account, display_name))
        if account in self.players:
            return RegistrationResult(RegistrationOutcome.RETURNING, self.players[account])
        if account != ADMIN and invite_code is None:
            return RegistrationResult(RegistrationOutcome.NOT_INVITED, None)
        if account != ADMIN and invite_code != "good":
            return RegistrationResult(RegistrationOutcome.INVALID_INVITE, None)
        player = Player(len(self.players) + 1, display_name, "UTC")
        self.players[account] = player
        return RegistrationResult(RegistrationOutcome.REGISTERED, player)


async def fake_create_invite(account: PlatformAccount) -> Invite | None:
    if account != ADMIN:
        return None
    return Invite("abc_-123", datetime(2026, 12, 31, 9, 30, tzinfo=UTC))


class FakeSettings:
    """Changes the players FakeRegister knows."""

    def __init__(self, register: FakeRegister) -> None:
        self._players = register.players

    async def find(self, account: PlatformAccount) -> Player | None:
        return self._players.get(account)

    async def set_timezone(self, account: PlatformAccount, timezone: str) -> Player | None:
        player = self._players.get(account)
        if player is not None:
            player = replace(player, timezone=timezone, timezone_confirmed=True)
            self._players[account] = player
        return player


class FakeDelete:
    """Knows one player, the admin."""

    def __init__(self, *, available: bool = True) -> None:
        self.available = available
        self.deleted: list[PlatformAccount] = []

    async def __call__(self, account: PlatformAccount, *, confirmed: bool) -> DeletionOutcome:
        if account != ADMIN:
            return DeletionOutcome.NOT_REGISTERED
        if not self.available:
            return DeletionOutcome.UNAVAILABLE
        if not confirmed:
            return DeletionOutcome.NEEDS_CONFIRMATION
        self.deleted.append(account)
        return DeletionOutcome.DELETED


def make_dispatcher(
    register: FakeRegister,
    before_update: BeforeUpdate | None = None,
    delete: FakeDelete | None = None,
) -> Dispatcher:
    commands = Commands(
        start=StartCommand(register, BUILD),
        invite=InviteCommand(fake_create_invite),
        delete=DeleteCommand(delete or FakeDelete()),
        timezone=TimezoneMenu(FakeSettings(register), FakeClock(NOW)),
    )
    return build_dispatcher(commands, before_update)


async def test_admin_start_registers_and_greets_with_build(
    bot: Bot, session: RecordingSession
) -> None:
    register = FakeRegister()
    dispatcher = make_dispatcher(register)

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))

    assert register.calls == [(PlatformAccount(Provider.TELEGRAM, str(ADMIN_ID)), "Purev")]
    [(chat_id, text)] = sent_texts(session)
    assert chat_id == ADMIN_ID
    assert "Signal acquired. Player registered: Purev." in text
    assert text.endswith("build 0.1.0 (a1b2c3d)")


async def test_second_start_welcomes_back(bot: Bot, session: RecordingSession) -> None:
    register = FakeRegister()
    dispatcher = make_dispatcher(register)

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))

    assert len(register.players) == 1
    assert "Signal reacquired. Welcome back, Purev." in sent_texts(session)[-1][1]


async def test_stranger_gets_no_reply(bot: Bot, session: RecordingSession) -> None:
    register = FakeRegister()
    dispatcher = make_dispatcher(register)

    await dispatcher.feed_update(bot, text_update(STRANGER_ID, "Eve"))

    assert register.players == {}
    assert sent_texts(session) == []


async def test_other_messages_are_ignored(bot: Bot, session: RecordingSession) -> None:
    register = FakeRegister()
    dispatcher = make_dispatcher(register)

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", text="hello"))

    assert register.calls == []
    assert sent_texts(session) == []


async def test_run_polling_closes_the_session(
    monkeypatch: pytest.MonkeyPatch, session: RecordingSession
) -> None:
    dispatcher = make_dispatcher(FakeRegister())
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

    dispatcher = make_dispatcher(FakeRegister(), before_update=hook)
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", text="hello"))

    assert calls == ["tick", "tick"]


async def test_invite_link_registers_a_stranger(bot: Bot, session: RecordingSession) -> None:
    register = FakeRegister()
    await make_dispatcher(register).feed_update(bot, text_update(STRANGER_ID, "Eve", "/start good"))

    [(chat_id, text)] = sent_texts(session)
    assert chat_id == STRANGER_ID
    assert "Player registered: Eve." in text


async def test_bad_invite_is_explained(bot: Bot, session: RecordingSession) -> None:
    register = FakeRegister()
    await make_dispatcher(register).feed_update(bot, text_update(STRANGER_ID, "Eve", "/start bad"))

    [(_, text)] = sent_texts(session)
    assert "Invite not accepted" in text
    assert register.players == {}


async def test_admin_gets_an_invite_link(bot: Bot, session: RecordingSession) -> None:
    await make_dispatcher(FakeRegister()).feed_update(
        bot, text_update(ADMIN_ID, "Purev", "/invite")
    )

    [(chat_id, text)] = sent_texts(session)
    assert chat_id == ADMIN_ID
    assert "https://t.me/rankrise_dev_bot?start=abc_-123" in text
    assert "Expires 2026-12-31 09:30 UTC." in text


async def test_invite_is_silent_for_others_and_in_groups(
    bot: Bot, session: RecordingSession
) -> None:
    dispatcher = make_dispatcher(FakeRegister())
    await dispatcher.feed_update(bot, text_update(STRANGER_ID, "Eve", "/invite"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/invite", "group"))
    assert sent_texts(session) == []


async def test_delete_asks_first_and_erases_on_confirm(bot: Bot, session: RecordingSession) -> None:
    delete = FakeDelete()
    dispatcher = make_dispatcher(FakeRegister(), delete=delete)

    for text in ("/delete", "/delete yes"):
        await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", text))
        assert 'To proceed, send within 10 minutes: "/delete confirm"' in sent_texts(session)[-1][1]
    assert delete.deleted == []

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/delete Confirm"))
    assert "Player erased." in sent_texts(session)[-1][1]
    assert delete.deleted == [ADMIN]


async def test_delete_is_silent_for_strangers_and_in_groups(
    bot: Bot, session: RecordingSession
) -> None:
    delete = FakeDelete()
    dispatcher = make_dispatcher(FakeRegister(), delete=delete)
    await dispatcher.feed_update(bot, text_update(STRANGER_ID, "Eve", "/delete confirm"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/delete confirm", "group"))
    assert sent_texts(session) == []
    assert delete.deleted == []


async def test_delete_says_when_it_is_unavailable(bot: Bot, session: RecordingSession) -> None:
    dispatcher = make_dispatcher(FakeRegister(), delete=FakeDelete(available=False))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/delete confirm"))
    assert "Nothing was erased." in sent_texts(session)[-1][1]


async def test_timezone_is_chosen_with_buttons_right_after_start(
    bot: Bot, session: RecordingSession
) -> None:
    register = FakeRegister()
    dispatcher = make_dispatcher(register)

    async def press(label: str) -> EditMessageText:
        """Tap a button on the latest message, and return what the message becomes."""
        shown = [m for m in session.requests if isinstance(m, SendMessage | EditMessageText)][-1]
        await dispatcher.feed_update(bot, button_update(ADMIN_ID, buttons(shown)[label]))
        edited, answered = session.requests[-2:]
        assert isinstance(edited, EditMessageText)
        assert isinstance(answered, AnswerCallbackQuery)
        return edited

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    assert "Berlin · 13:05" in buttons(await press("Europe"))
    assert "Asia" in buttons(await press("« Regions"))
    await press("Asia")
    done = await press("Ulaanbaatar · 20:05")

    assert "Timezone set: Ulaanbaatar. Local time 20:05." in (done.text or "")
    assert buttons(done) == {}
    assert register.players[ADMIN].timezone == "Asia/Ulaanbaatar"

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    welcome = session.requests[-1]
    assert isinstance(welcome, SendMessage)
    assert buttons(welcome) == {}
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/timezone"))
    assert "Current timezone: Asia/Ulaanbaatar." in sent_texts(session)[-1][1]


async def test_timezone_is_silent_for_strangers_and_unknown_choices(
    bot: Bot, session: RecordingSession
) -> None:
    register = FakeRegister()
    dispatcher = make_dispatcher(register)
    await dispatcher.feed_update(bot, text_update(STRANGER_ID, "Eve", "/timezone"))
    for action in ("tz:regions", "tz:region:Europe", "tz:set:Europe/Berlin"):
        await dispatcher.feed_update(bot, button_update(STRANGER_ID, action))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    for action in ("tz:region:Atlantis", "tz:set:Europe/Atlantis"):
        await dispatcher.feed_update(bot, button_update(ADMIN_ID, action))

    assert not register.players[ADMIN].timezone_confirmed
    assert [type(m) for m in session.requests].count(AnswerCallbackQuery) == 5
    assert not [m for m in session.requests if isinstance(m, EditMessageText)]
    assert [chat_id for chat_id, _ in sent_texts(session)] == [ADMIN_ID]


@pytest.mark.parametrize(
    ("error", "raised"), [("Bad Request: message is not modified", False), ("Bad Request", True)]
)
async def test_double_taps_are_harmless(
    bot: Bot, session: RecordingSession, monkeypatch: pytest.MonkeyPatch, error: str, raised: bool
) -> None:
    dispatcher = make_dispatcher(FakeRegister())
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))

    async def refuse(self: Message, text: str, **_: object) -> None:
        raise TelegramBadRequest(EditMessageText(text=text), error)

    monkeypatch.setattr(Message, "edit_text", refuse)
    update = button_update(ADMIN_ID, "tz:region:Europe")
    if raised:
        with pytest.raises(TelegramBadRequest):
            await dispatcher.feed_update(bot, update)
    else:
        await dispatcher.feed_update(bot, update)
        assert isinstance(session.requests[-1], AnswerCallbackQuery)
