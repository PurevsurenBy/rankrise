"""Commands through the real dispatcher, outbound calls captured."""

from collections import Counter
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import AnswerCallbackQuery, EditMessageText, GetMe, SendMessage
from aiogram.types import CallbackQuery, Message

from rankrise.chat.adapters.telegram.bot import BeforeUpdate
from rankrise.chat.api import (
    BuildInfo,
    Commands,
    DeleteMenu,
    EquipmentMenu,
    FitnessMenu,
    InviteMenu,
    MainMenu,
    PenaltyMenu,
    QuestMenu,
    RestMenu,
    SettingsMenu,
    StartCommand,
    StatusMenu,
    TimezoneMenu,
    build_dispatcher,
    run_polling,
)
from rankrise.chat.application.quest import add_buttons, fix_buttons, task_action
from rankrise.chat.domain.reply import MAX_PER_ROW, MAX_ROWS, Rows
from rankrise.chat.domain.timezones import REGIONS
from rankrise.game.application.rest import Rest
from rankrise.game.application.scores import Scores
from rankrise.game.domain.awards import CLEAR_SOURCE, PENALTY_CLEAR_SOURCE, Award
from rankrise.game.domain.rest import Cover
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
from rankrise.quests.api import (
    CATALOG,
    EQUIPMENT,
    Fitness,
    FitnessLevel,
    Task,
    TaskProgress,
)
from rankrise.quests.application.penalty import PenaltyQuests
from rankrise.quests.application.progress import QuestLog
from rankrise.quests.application.tasks import AssignedTasks
from rankrise.quests.domain.assignment import DayStart, available_tasks
from rankrise.quests.domain.penalty import ClosedDays, Penalty
from tests.telegram_fakes import (
    RecordingSession,
    button_update,
    buttons,
    sent_texts,
    text_update,
    visible,
)

NOW = datetime(2026, 12, 25, 12, 5, tzinfo=UTC)
ADMIN_ID = 1001
STRANGER_ID = 2002
ADMIN = PlatformAccount(Provider.TELEGRAM, str(ADMIN_ID))
BUILD = BuildInfo(version="0.1.0")


class FakeRegister:
    """Admins and holders of the code "good" may register; remembered across calls."""

    def __init__(self, *, region_set: bool = False) -> None:
        self.region_set = region_set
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
        player = Player(len(self.players) + 1, display_name, "UTC", self.region_set)
        self.players[account] = player
        return RegistrationResult(RegistrationOutcome.REGISTERED, player)


class FakeCreateInvite:
    def __init__(self) -> None:
        self.created = 0

    def allowed(self, account: PlatformAccount) -> bool:
        return account == ADMIN

    async def __call__(self, account: PlatformAccount, *, group: bool = False) -> Invite | None:
        if not self.allowed(account):
            return None
        self.created += 1
        expires_at = datetime(2026, 12, 31, 9, 30, tzinfo=UTC)
        return Invite("group_-456", expires_at, 30) if group else Invite("abc_-123", expires_at)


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


class FakeExclusions:
    """Stores what players cannot do; the real assignment runs on top of it."""

    def __init__(self) -> None:
        self.keys: dict[int, Sequence[str]] = {}

    async def load(self, user_id: int) -> Sequence[str] | None:
        return self.keys.get(user_id)

    async def save(self, user_id: int, task_keys: Sequence[str]) -> None:
        self.keys[user_id] = task_keys


class FakeEquipment:
    """Players have nothing at home, unless a test says otherwise or has not asked them yet."""

    def __init__(self, *, asked: bool = True) -> None:
        self.keys: dict[int, Sequence[str]] = {}
        self._default: Sequence[str] | None = [] if asked else None

    async def load(self, user_id: int) -> Sequence[str] | None:
        return self.keys.get(user_id, self._default)

    async def save(self, user_id: int, equipment_keys: Sequence[str]) -> None:
        self.keys[user_id] = equipment_keys


class FakeFitness:
    """Players are of medium fitness, unless a test says otherwise or has not asked them yet."""

    def __init__(self, *, asked: bool = True) -> None:
        self.saved: dict[int, Fitness] = {}
        medium = Fitness(FitnessLevel.MEDIUM, FitnessLevel.MEDIUM)
        self._default = medium if asked else None

    async def load(self, user_id: int) -> Fitness | None:
        return self.saved.get(user_id, self._default)

    async def save(self, user_id: int, fitness: Fitness) -> None:
        self.saved[user_id] = fitness


class FakeDays:
    """Every day can be made of the same tasks, so changing tasks.toml breaks no chat test."""

    async def load(self, user_id: int, day: date) -> DayStart:
        return DayStart(
            {
                "push_ups": 20,
                "squats": 30,
                "walk": 20,
                "water": 6,
                "reading": 15,
                "deep_work": 30,
                "meditation": 5,
            }
        )

    async def begin(self, user_id: int, day: date, start: DayStart) -> DayStart:
        raise NotImplementedError


class FakeProgress:
    def __init__(self) -> None:
        self.done: dict[tuple[int, date], dict[str, int]] = {}

    async def load(self, user_id: int, day: date) -> Mapping[str, int]:
        return self.done.get((user_id, day), {})

    async def save(self, user_id: int, day: date, task_key: str, done: int) -> None:
        self.done.setdefault((user_id, day), {})[task_key] = done


class FakeAwards:
    def __init__(self) -> None:
        self.days: dict[tuple[int, date], Sequence[Award]] = {}
        self.taken: dict[tuple[int, date], int] = {}

    async def replace_day(
        self, user_id: int, day: date, awards: Sequence[Award], *, penalty: bool = False
    ) -> tuple[int, int]:
        before = await self.total_xp(user_id)
        kept = [
            award
            for award in self.days.get((user_id, day), ())
            if (award.source == PENALTY_CLEAR_SOURCE) != penalty
        ]
        self.days[user_id, day] = [*kept, *awards]
        return before, await self.total_xp(user_id)

    async def xp_earned(self, user_id: int, day: date) -> int:
        return sum(award.xp for award in self.days.get((user_id, day), ()))

    async def total_xp(self, user_id: int, through: date | None = None) -> int:
        return sum(
            award.xp
            for (owner, day), awards in self.days.items()
            if owner == user_id and (through is None or day <= through)
            for award in awards
        ) - sum(
            xp
            for (owner, day), xp in self.taken.items()
            if owner == user_id and (through is None or day <= through)
        )

    async def take_xp(self, user_id: int, day: date, xp: int) -> None:
        self.taken[user_id, day] = xp

    async def xp_taken(self, user_id: int, day: date) -> int:
        return self.taken.get((user_id, day), 0)

    async def stats(self, user_id: int) -> Mapping[str, int]:
        return Counter(award.stat for award in self._of(user_id) if award.stat is not None)

    async def cleared_days(self, user_id: int) -> Collection[date]:
        return {
            day
            for (owner, day), awards in self.days.items()
            if owner == user_id and any(award.source == CLEAR_SOURCE for award in awards)
        }

    def _of(self, user_id: int) -> list[Award]:
        return [award for key, day in self.days.items() if key[0] == user_id for award in day]


class FakeRestDays:
    def __init__(self) -> None:
        self.days: dict[int, dict[date, Cover]] = {}

    async def covered_days(self, user_id: int) -> Mapping[date, Cover]:
        return self.days.get(user_id, {})

    async def cover(self, user_id: int, days: Sequence[date], cover: Cover) -> None:
        self.days.setdefault(user_id, {}).update(dict.fromkeys(days, cover))

    async def uncover_from(self, user_id: int, day: date) -> None:
        self.days[user_id] = {d: c for d, c in self.days.get(user_id, {}).items() if d < day}


class FakePenalties:
    def __init__(self) -> None:
        self.due: dict[tuple[int, date], Penalty] = {}

    async def load(self, user_id: int, day: date) -> Penalty | None:
        return self.due.get((user_id, day))

    async def issue(self, user_id: int, day: date, penalty: Penalty) -> None:
        raise NotImplementedError

    async def replace(self, user_id: int, day: date, penalty: Penalty) -> None:
        self.due[user_id, day] = penalty

    async def closed(self, user_id: int) -> ClosedDays | None:
        raise NotImplementedError

    async def close(self, user_id: int, closed: ClosedDays) -> None:
        raise NotImplementedError


class FakeUpdateLog:
    def __init__(self) -> None:
        self.claimed: set[tuple[int, int]] = set()

    async def claim(self, bot_id: int, update_id: int) -> bool:
        update = (bot_id, update_id)
        if update in self.claimed:
            return False
        self.claimed.add(update)
        return True


class FakeDelete:
    """Knows one player, the admin. Like the real one, it refuses unannounced confirmations."""

    def __init__(self, *, available: bool = True) -> None:
        self.available = available
        self.asked = False
        self.deleted: list[PlatformAccount] = []

    async def __call__(self, account: PlatformAccount, *, confirmed: bool) -> DeletionOutcome:
        if account != ADMIN:
            return DeletionOutcome.NOT_REGISTERED
        if not self.available:
            return DeletionOutcome.UNAVAILABLE
        if not confirmed or not self.asked:
            self.asked = True
            return DeletionOutcome.NEEDS_CONFIRMATION
        self.deleted.append(account)
        return DeletionOutcome.DELETED


def assigned_to(exclusions: FakeExclusions) -> AssignedTasks:
    """The tasks of players without any XP."""
    return AssignedTasks(
        exclusions,
        FakeEquipment(),
        FakeFitness(),
        FakeDays(),
        Scores(FakeAwards(), FakeRestDays()),
    )


def make_dispatcher(
    register: FakeRegister,
    before_update: BeforeUpdate | None = None,
    delete: FakeDelete | None = None,
    exclusions: FakeExclusions | None = None,
    equipment: FakeEquipment | None = None,
    fitness: FakeFitness | None = None,
    progress: FakeProgress | None = None,
    clock: FakeClock | None = None,
    invites: FakeCreateInvite | None = None,
    rest_days: FakeRestDays | None = None,
    awards: FakeAwards | None = None,
    penalties: FakePenalties | None = None,
) -> Dispatcher:
    settings = FakeSettings(register)
    clock = clock or FakeClock(NOW)
    awards, rest_days = awards or FakeAwards(), rest_days or FakeRestDays()
    scores = Scores(awards, rest_days)
    tasks = AssignedTasks(
        exclusions or FakeExclusions(),
        equipment or FakeEquipment(),
        fitness or FakeFitness(),
        FakeDays(),
        scores,
    )
    penalty_quests = PenaltyQuests(tasks, penalties or FakePenalties())
    log = QuestLog(tasks, progress or FakeProgress())
    quest = QuestMenu(settings, tasks, log, scores, penalty_quests, clock)
    invites = invites or FakeCreateInvite()
    main_menu = MainMenu(settings, tasks, log, scores, penalty_quests, BUILD, clock)
    settings_menu = SettingsMenu(settings, tasks, invites.allowed, clock)
    commands = Commands(
        start=StartCommand(register, tasks, main_menu, BUILD),
        main=main_menu,
        settings=settings_menu,
        invite=InviteMenu(invites),
        delete=DeleteMenu(delete or FakeDelete()),
        timezone=TimezoneMenu(settings, tasks, settings_menu, clock),
        equipment=EquipmentMenu(settings, tasks, settings_menu),
        fitness=FitnessMenu(settings, tasks, settings_menu),
        quest=quest,
        penalty=PenaltyMenu(settings, penalty_quests, scores, clock),
        status=StatusMenu(settings, scores, clock),
        rest=RestMenu(settings, Rest(rest_days, awards), clock),
    )
    return build_dispatcher(commands, FakeUpdateLog(), before_update)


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
    assert text.endswith("build 0.1.0")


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
        "rankrise.chat.adapters.telegram.bot.Bot",
        lambda token, default: Bot(token, session, default),
    )

    await run_polling("42:TEST", dispatcher)

    assert [type(m) for m in session.requests] == [GetMe]
    assert [bot.default.parse_mode for bot in polled] == [ParseMode.HTML]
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
    invites = FakeCreateInvite()
    dispatcher = make_dispatcher(FakeRegister(), invites=invites)
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/invite"))
    offer = sent_texts(session)[-1][1]
    assert "A personal link registers one player and expires after 7 days." in offer
    assert "A group link registers the first 30 players and expires after 90 days." in offer
    assert invites.created == 0  # looking creates nothing

    text = (await tap(dispatcher, bot, session, "Personal link")).text or ""
    assert invites.created == 1
    assert "Valid for one player." in text
    assert "https://t.me/rankrise_dev_bot?start=abc_-123" in text
    assert "Expires 2026-12-31 09:30 UTC." in text

    await tap(dispatcher, bot, session, "« Back")
    text = (await tap(dispatcher, bot, session, "Group link")).text or ""
    assert invites.created == 2
    assert "Valid for the first 30 players." in text
    assert "https://t.me/rankrise_dev_bot?start=group_-456" in text


async def test_invite_is_silent_for_others_and_in_groups(
    bot: Bot, session: RecordingSession
) -> None:
    invites = FakeCreateInvite()
    dispatcher = make_dispatcher(FakeRegister(), invites=invites)
    await dispatcher.feed_update(bot, text_update(STRANGER_ID, "Eve", "/invite"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/invite", "group"))
    # An old message in a group may still have buttons; they stop loading and do nothing.
    for action in ("invite:open", "invite:issue", "invite:group"):
        await dispatcher.feed_update(bot, button_update(STRANGER_ID, action))
        await dispatcher.feed_update(bot, button_update(ADMIN_ID, action, chat_type="group"))
    assert {type(m) for m in session.requests} == {AnswerCallbackQuery}
    assert invites.created == 0


async def test_delete_asks_first_and_erases_on_confirm(bot: Bot, session: RecordingSession) -> None:
    delete = FakeDelete()
    dispatcher = make_dispatcher(FakeRegister(), delete=delete)

    for text in ("/delete", "/delete confirm"):
        await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", text))
        assert "To proceed, confirm within 10 minutes." in sent_texts(session)[-1][1]
    assert delete.deleted == []

    erased = await tap(dispatcher, bot, session, "Erase everything")
    assert "Player erased." in (erased.text or "")
    assert buttons(erased) == {}
    assert delete.deleted == [ADMIN]


async def test_a_late_confirmation_erases_nothing(bot: Bot, session: RecordingSession) -> None:
    delete = FakeDelete()
    dispatcher = make_dispatcher(FakeRegister(), delete=delete)
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/delete"))
    delete.asked = False  # as after 10 minutes or a restart

    late = await tap(dispatcher, bot, session, "Erase everything")
    assert "Confirmation expired. Nothing was erased." in (late.text or "")
    assert delete.deleted == []
    await tap(dispatcher, bot, session, "Erase everything")
    assert delete.deleted == [ADMIN]


async def test_delete_is_silent_for_strangers_and_in_groups(
    bot: Bot, session: RecordingSession
) -> None:
    delete = FakeDelete()
    dispatcher = make_dispatcher(FakeRegister(), delete=delete)
    await dispatcher.feed_update(bot, text_update(STRANGER_ID, "Eve", "/delete"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/delete", "group"))
    assert sent_texts(session) == []
    assert delete.deleted == []


async def test_delete_says_when_it_is_unavailable(bot: Bot, session: RecordingSession) -> None:
    dispatcher = make_dispatcher(FakeRegister(), delete=FakeDelete(available=False))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/delete"))
    assert "Nothing was erased." in sent_texts(session)[-1][1]


def buttons_of_last(session: RecordingSession) -> dict[str, str]:
    last = session.requests[-1]
    assert isinstance(last, SendMessage | EditMessageText)
    return buttons(last)


async def tap(
    dispatcher: Dispatcher, bot: Bot, session: RecordingSession, label: str
) -> EditMessageText:
    """Tap a button on the latest message, and return what the message becomes."""
    shown = [m for m in session.requests if isinstance(m, SendMessage | EditMessageText)][-1]
    await dispatcher.feed_update(bot, button_update(ADMIN_ID, buttons(shown)[label]))
    # Making an invite link also asks Telegram for the bot's name.
    answered, edited = [m for m in session.requests if not isinstance(m, GetMe)][-2:]
    assert isinstance(answered, AnswerCallbackQuery)
    assert isinstance(edited, EditMessageText)
    return edited.model_copy(update={"text": visible(edited.text)})


async def test_onboarding_with_buttons_right_after_start(
    bot: Bot, session: RecordingSession
) -> None:
    register = FakeRegister()
    exclusions, equipment = FakeExclusions(), FakeEquipment(asked=False)
    fitness = FakeFitness(asked=False)
    dispatcher = make_dispatcher(
        register, exclusions=exclusions, equipment=equipment, fitness=fitness
    )

    async def press(label: str) -> EditMessageText:
        return await tap(dispatcher, bot, session, label)

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    assert "Berlin · 13:05" in buttons(await press("Europe"))
    assert "Asia" in buttons(await press("« Back"))
    await press("Asia")
    await press("Later ›")
    done = await press("Ulaanbaatar · 20:05")

    assert "Timezone set: Ulaanbaatar. Local time 20:05." in (done.text or "")
    assert register.players[ADMIN].timezone == "Asia/Ulaanbaatar"
    assert "Mark what you have at home." in (done.text or "")

    # Coming back halfway continues with the equipment, then the fitness, and then the limits.
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    assert "Mark what you have at home." in sent_texts(session)[-1][1]
    await press("▢ Dumbbells")
    strength = await press("Confirm")
    assert equipment.keys == {1: ["dumbbells"]}
    assert "How many push-ups can you do in a row?" in (strength.text or "")
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    assert "How many push-ups can you do in a row?" in sent_texts(session)[-1][1]
    endurance = await press("Fewer than 10")
    assert "How long can you run without a break?" in (endurance.text or "")
    assert fitness.saved == {}
    limits = await press("5 to 20 min")
    assert fitness.saved == {1: Fitness(FitnessLevel.LOW, FitnessLevel.MEDIUM)}
    assert "Mark what you cannot do." in (limits.text or "")
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    assert "Mark what you cannot do." in sent_texts(session)[-1][1]
    assert "✓ Fewer than 10" in buttons(await press("« Back"))
    assert "✓ Dumbbells" in buttons(await press("« Back"))
    assert "Asia" in buttons(await press("« Back"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    await press("▢ Push-ups")
    marked = await press("▢ Squats")
    assert "Marked: 2 of up to 11." in (marked.text or "")
    assert "✕ Squats" in buttons(marked)
    assigned = await press("Confirm")
    text = assigned.text or ""
    assert "Daily Quest assigned." in text
    assert text.count("▢") == 4
    assert "▢ Walk · 20 min" in text  # the only physical task left
    assert len(buttons(assigned)) == 5  # the tasks and Back
    assert exclusions.keys == {1: ["push_ups", "squats"]}

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    welcome = session.requests[-1]
    assert isinstance(welcome, SendMessage)
    assert list(buttons(welcome)) == ["Daily Quest", "Status", "Rest", "Settings"]
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/timezone"))
    assert "Current timezone: Asia/Ulaanbaatar." in sent_texts(session)[-1][1]
    await press("Europe")
    settings = (await press("Berlin · 13:05")).text or ""
    assert "Timezone set: Berlin.\nTimezone: Europe/Berlin\nLocal time: 13:05" in settings
    assert "Cannot do: Push-ups, Squats" in settings


async def test_quest_and_limits_commands(bot: Bot, session: RecordingSession) -> None:
    exclusions = FakeExclusions()
    dispatcher = make_dispatcher(FakeRegister(region_set=True), exclusions=exclusions)
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))

    # Without an answer about limits there is no quest yet.
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/quest"))
    assert "Mark what you cannot do." in sent_texts(session)[-1][1]
    await tap(dispatcher, bot, session, "Confirm")
    assert exclusions.keys == {1: []}
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/quest"))
    assert "Daily Quest assigned." in sent_texts(session)[-1][1]

    physical = [task for task in available_tasks([]) if task.physical]
    assert len(physical) == 8
    exclusions.keys[1] = [task.key for task in physical]
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/limits"))
    menu = session.requests[-1]
    assert isinstance(menu, SendMessage)
    assert "Marked: 8 of up to 8." in visible(menu.text)
    # A ninth mark is refused until another one is removed, which may be on another page.
    await tap(dispatcher, bot, session, "More ›")
    refused = await tap(dispatcher, bot, session, "▢ Water")
    names = ", ".join(task.name for task in physical)
    assert f"Marked: 8 of up to 8.\n{names}\nLimit reached." in (refused.text or "")
    assert "▢ Water" in buttons(refused)  # still on its page
    for label in ("✕ Running", "▢ Water", "Confirm"):
        assert "Limit reached." not in ((await tap(dispatcher, bot, session, label)).text or "")
    assert set(exclusions.keys[1]) == {task.key for task in physical} - {"running"} | {"water"}


async def test_recording_progress_until_the_quest_is_cleared(
    bot: Bot, session: RecordingSession
) -> None:
    # Leaves Walk, Water, Reading, Deep work and Meditation; day and player pick four.
    exclusions, progress, clock = FakeExclusions(), FakeProgress(), FakeClock(NOW)
    exclusions.keys[1] = ["push_ups", "squats"]
    dispatcher = make_dispatcher(
        FakeRegister(region_set=True), exclusions=exclusions, progress=progress, clock=clock
    )
    today = progress.done.setdefault((1, NOW.date()), {})

    async def press(label: str) -> EditMessageText:
        return await tap(dispatcher, bot, session, label)

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/quest"))
    quest = session.requests[-1]
    assert isinstance(quest, SendMessage)
    old_buttons = buttons(quest)
    del old_buttons["« Back"]
    assert "Level 1 · 0 of 50 XP · 0 today" in visible(quest.text)

    opened = await press("Walk")
    assert "Walk · 20 min\nSelect how much to add." in (opened.text or "")
    assert list(buttons(opened)) == ["+5", "+10", "+15", "+20", "« Back"]
    assert "Daily Quest assigned." in ((await press("« Back")).text or "")
    assert today == {}

    # Adding stays on the task until it is complete.
    await press("Walk")
    await press("+5")
    added = await press("+10")
    assert "Walk · 15 of 20 min" in (added.text or "")
    assert list(buttons(added)) == ["+5", "Fix total", "« Back"]
    text = (await press("+5")).text or ""
    assert "✓ Walk · 20 min" in text
    assert "1 of 4 complete." in text
    assert "Level 1 · 30 of 50 XP · 30 today" in text
    assert today == {"walk": 20}

    # A complete task can still be fixed.
    complete = await press("✓ Walk")
    assert list(buttons(complete)) == ["Fix total", "« Back"]
    totals = await press("Fix total")
    assert "Select the correct total for today." in (totals.text or "")
    assert list(buttons(totals)) == ["0", "5", "10", "15", "20", "« Back"]
    assert "Task complete." in ((await press("« Back")).text or "")
    await press("Fix total")
    assert "Walk · 10 of 20 min" in ((await press("10")).text or "")
    assert today == {"walk": 10}
    await press("« Back")

    for label in old_buttons:
        shown = await press(label)
        amounts = [name for name in buttons(shown) if name.startswith("+")]
        if amounts:
            shown = await press(amounts[-1])
    assert "Daily Quest cleared." in (shown.text or "")
    assert "Select a task" not in (shown.text or "")
    assert len(today) == 4
    # Four tasks and the clear bonus: 150 XP, of which level 1 took 50.
    level = "Level 2 · 100 of 110 XP · 150 today\n▰▰▰▰▰▰▰▰▰▱ 90%"
    assert f"{level}\nStreak: 1 day\n" in (shown.text or "")

    # After midnight, a button in the old message records nothing and shows the new quest.
    clock.advance(timedelta(days=1))
    recorded = dict(today)
    await dispatcher.feed_update(bot, button_update(ADMIN_ID, old_buttons["Walk"] + ":0:5"))
    [edited] = [m for m in session.requests[-2:] if isinstance(m, EditMessageText)]
    text = visible(edited.text)
    assert "That quest is over. Nothing recorded." in text
    assert "Daily Quest assigned." in text
    assert progress.done == {(1, NOW.date()): recorded}

    # The streak survives until a whole day passes without a clear.
    assert "Streak: 1 day" in text
    clock.advance(timedelta(days=1))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/quest"))
    assert "Streak" not in sent_texts(session)[-1][1]
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/status"))
    assert "Streak: 0 days" in sent_texts(session)[-1][1]


async def test_leveling_up_and_status(bot: Bot, session: RecordingSession) -> None:
    exclusions, progress = FakeExclusions(), FakeProgress()
    exclusions.keys[1] = ["push_ups", "squats"]  # Walk is assigned, as the only physical task
    dispatcher = make_dispatcher(
        FakeRegister(region_set=True), exclusions=exclusions, progress=progress
    )

    async def press(label: str) -> str:
        return (await tap(dispatcher, bot, session, label)).text or ""

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    quest = await assigned_to(exclusions).on(1, NOW.date()) or ()
    other = next(task for task in quest if task.key not in ("walk", "water"))  # another stat
    progress.done[1, NOW.date()] = {other.key: other.target}
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/quest"))

    await press("Walk")
    assert "Level 2 reached." not in await press("+10")  # 45 XP
    assert "Level 2 reached.\nWalk · 15 of 20 min" in await press("+5")  # 52 XP
    assert "reached" not in await press("+5")  # said once
    await press("« Back")
    status = await press("Status")
    assert "Player: Purev\nRank E\nNext: rank D at level 6\nLevel 2 · 10 of 110 XP\n" in status
    assert "▱▱▱▱▱▱▱▱▱▱ 9%\nTotal: 60 XP" in status
    assert "Vitality: 1" in status
    assert f"{other.stat.capitalize()}: 1" in status

    # Fixing a mistake takes its XP back.
    for label in ("« Back", "Daily Quest", "✓ Walk", "Fix total", "0"):
        await press(label)
    assert "Level 1 · 30 of 50 XP · 30 today" in await press("« Back")

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/status"))
    assert "Total: 30 XP" in sent_texts(session)[-1][1]
    sent = len(sent_texts(session))
    await dispatcher.feed_update(bot, text_update(STRANGER_ID, "Eve", "/status"))
    assert len(sent_texts(session)) == sent


async def test_a_double_tap_adds_only_once(bot: Bot, session: RecordingSession) -> None:
    exclusions, progress = FakeExclusions(), FakeProgress()
    exclusions.keys[1] = ["push_ups", "squats"]  # Walk is assigned, as the only physical task
    dispatcher = make_dispatcher(
        FakeRegister(region_set=True), exclusions=exclusions, progress=progress
    )
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/quest"))
    opened = await tap(dispatcher, bot, session, "Walk")

    for _ in range(2):
        await dispatcher.feed_update(bot, button_update(ADMIN_ID, buttons(opened)["+5"]))
        edited = session.requests[-1]
        assert isinstance(edited, EditMessageText)
        assert "Walk · 5 of 20 min" in visible(edited.text)
    assert progress.done == {(1, NOW.date()): {"walk": 5}}


async def test_forged_task_buttons_record_nothing(bot: Bot, session: RecordingSession) -> None:
    exclusions, progress = FakeExclusions(), FakeProgress()
    exclusions.keys[1] = ["push_ups", "squats"]  # Walk is assigned, as the only physical task
    dispatcher = make_dispatcher(
        FakeRegister(region_set=True), exclusions=exclusions, progress=progress
    )
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    day = NOW.date()
    await dispatcher.feed_update(bot, button_update(STRANGER_ID, f"log:{day}:walk:0:5"))
    choices = ("walk:0:21", "walk:0:x", "walk:0", "squats:0:5", "nap")
    for action in (*(f"{day}:{choice}" for choice in choices), "x", ""):
        await dispatcher.feed_update(bot, button_update(ADMIN_ID, f"log:{action}"))
        assert isinstance(session.requests[-1], EditMessageText)
        assert "Nothing recorded." in visible(session.requests[-1].text)
    assert progress.done == {}


async def test_quest_is_silent_for_strangers_and_bad_buttons(
    bot: Bot, session: RecordingSession
) -> None:
    exclusions = FakeExclusions()
    dispatcher = make_dispatcher(FakeRegister(region_set=True), exclusions=exclusions)
    for command in ("/quest", "/limits"):
        await dispatcher.feed_update(bot, text_update(STRANGER_ID, "Eve", command))
    await dispatcher.feed_update(bot, button_update(STRANGER_ID, "limit:save:0"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    # More marks than allowed, a task that does not exist, and nonsense.
    too_many = sum(1 << task.id for task in available_tasks([])[:9])
    for action in (f"limit:save:{too_many}", f"limit:save:{1 << 99}", "limit:toggle:x", "limit:"):
        await dispatcher.feed_update(bot, button_update(ADMIN_ID, action))

    assert exclusions.keys == {}
    assert not [m for m in session.requests if isinstance(m, EditMessageText)]
    assert [chat_id for chat_id, _ in sent_texts(session)] == [ADMIN_ID]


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


async def test_an_update_delivered_twice_is_handled_once(
    bot: Bot, session: RecordingSession
) -> None:
    register = FakeRegister()
    dispatcher = make_dispatcher(register)
    update = text_update(ADMIN_ID, "Purev")

    await dispatcher.feed_update(bot, update)
    await dispatcher.feed_update(bot, update)
    assert len(register.calls) == 1
    assert len(sent_texts(session)) == 1

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    assert len(register.calls) == 2


async def test_nothing_comes_before_the_region(bot: Bot, session: RecordingSession) -> None:
    register, exclusions, progress = FakeRegister(), FakeExclusions(), FakeProgress()
    dispatcher = make_dispatcher(register, exclusions=exclusions, progress=progress)
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    regions = buttons_of_last(session)
    assert "Europe" in regions

    for command in ("/quest", "/limits", "/status", "/rest", "/start"):
        await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", command))
        assert "Select your region." in sent_texts(session)[-1][1]
        assert buttons_of_last(session) == regions
    day = NOW.date()
    menus = ("menu:main", "menu:settings", "limit:open", "tz:regions", "rest:open", "penalty:open")
    gear = ("gear:open", "gear:save:1", "fit:open", "fit:save:low:low")
    for action in (
        *menus,
        *gear,
        "limit:save:0",
        "limit:toggle:1",
        "log:quest",
        f"log:{day}:walk:0:5",
    ):
        await dispatcher.feed_update(bot, button_update(ADMIN_ID, action))
        assert buttons_of_last(session) == regions
    await dispatcher.feed_update(bot, button_update(ADMIN_ID, "status:show"))
    assert buttons_of_last(session) == regions
    assert exclusions.keys == {}
    assert progress.done == {}

    # The region leads on to the equipment, then the limits, and those to the first quest.
    await tap(dispatcher, bot, session, "Europe")
    assert "Mark what you have at home." in (
        (await tap(dispatcher, bot, session, "Berlin · 13:05")).text or ""
    )
    assert "Mark what you cannot do." in (
        (await tap(dispatcher, bot, session, "Confirm")).text or ""
    )
    assert "Daily Quest assigned." in ((await tap(dispatcher, bot, session, "Confirm")).text or "")


async def test_start_is_silent_in_groups(bot: Bot, session: RecordingSession) -> None:
    register = FakeRegister()
    dispatcher = make_dispatcher(register)
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/start", "group"))
    assert register.calls == []
    assert sent_texts(session) == []


async def test_a_name_with_markup_is_shown_as_it_is(bot: Bot, session: RecordingSession) -> None:
    dispatcher = make_dispatcher(FakeRegister(region_set=True))
    name = "<b>Tom</i> & <3"
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, name))
    assert f"Player registered: {name}." in sent_texts(session)[-1][1]
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, name, "/status"))
    assert f"Player: {name}\n" in sent_texts(session)[-1][1]


async def test_a_message_that_cannot_be_edited_is_replaced(
    bot: Bot, session: RecordingSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    dispatcher = make_dispatcher(FakeRegister())
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))

    await dispatcher.feed_update(bot, button_update(ADMIN_ID, "tz:region:Europe", accessible=False))
    assert "Berlin · 13:05" in buttons_of_last(session)

    async def refuse(self: Message, text: str, **_: object) -> None:
        error = "Bad Request: message can't be edited"
        raise TelegramBadRequest(EditMessageText(text=text), error)

    monkeypatch.setattr(Message, "edit_text", refuse)
    await dispatcher.feed_update(bot, button_update(ADMIN_ID, "tz:region:Asia"))
    assert "Tbilisi · 16:05" in buttons_of_last(session)
    assert len(sent_texts(session)) == 3


async def test_buttons_are_answered_first_and_work_without_an_answer(
    bot: Bot, session: RecordingSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    dispatcher = make_dispatcher(FakeRegister())
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    await dispatcher.feed_update(bot, button_update(ADMIN_ID, "tz:region:Europe"))
    assert [type(m) for m in session.requests[-2:]] == [AnswerCallbackQuery, EditMessageText]

    # Even a button no handler knows stops loading.
    await dispatcher.feed_update(bot, button_update(ADMIN_ID, "gone"))
    assert isinstance(session.requests[-1], AnswerCallbackQuery)

    async def refuse(self: CallbackQuery, **_: object) -> None:
        raise TelegramBadRequest(
            AnswerCallbackQuery(callback_query_id=self.id), "Bad Request: query is too old"
        )

    monkeypatch.setattr(CallbackQuery, "answer", refuse)
    await dispatcher.feed_update(bot, button_update(ADMIN_ID, "tz:region:Asia"))
    assert "Tbilisi · 16:05" in buttons_of_last(session)


async def test_every_screen_leads_back_to_its_parent(bot: Bot, session: RecordingSession) -> None:
    exclusions = FakeExclusions()
    exclusions.keys[1] = ["push_ups", "squats"]  # Walk is assigned, as the only physical task
    dispatcher = make_dispatcher(FakeRegister(region_set=True), exclusions=exclusions)
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    screens: dict[str, dict[str, Any]] = {
        "Daily Quest": {"Walk": {}},
        "Status": {},
        "Rest": {},
        "Settings": {
            "Equipment": {},
            "Fitness": {"Fewer than 10": {}},
            "Limits": {},
            "Timezone": {"Europe": {}},
            "Invite": {"Personal link": {}, "Group link": {}},
            "Delete data": {},
        },
    }

    async def walk(children: Mapping[str, Mapping[str, Any]], parent: str) -> None:
        for label, deeper in children.items():
            screen = await tap(dispatcher, bot, session, label)
            markup = screen.reply_markup
            assert markup is not None
            assert "« Back" in [button.text for button in markup.inline_keyboard[-1]]
            await walk(deeper, screen.text or "")
            assert (await tap(dispatcher, bot, session, "« Back")).text == parent

    main = sent_texts(session)[-1][1]
    assert "Signal stable. Player: Purev · Rank E.\nDaily Quest: 0 of 4 complete\nLevel 1" in main
    await walk(screens, main)
    assert len(sent_texts(session)) == 1  # every screen replaced the one before


async def test_only_admins_see_the_invite_button(bot: Bot, session: RecordingSession) -> None:
    exclusions = FakeExclusions()
    exclusions.keys[1] = []
    dispatcher = make_dispatcher(FakeRegister(region_set=True), exclusions=exclusions)
    await dispatcher.feed_update(bot, text_update(STRANGER_ID, "Eve", "/start good"))
    await dispatcher.feed_update(bot, button_update(STRANGER_ID, "menu:settings"))
    settings = session.requests[-1]
    assert isinstance(settings, EditMessageText)
    assert "Cannot do: nothing marked" in visible(settings.text)
    assert list(buttons(settings)) == [
        "Equipment",
        "Fitness",
        "Limits",
        "Timezone",
        "Delete data",
        "« Back",
    ]


async def test_menus_wait_for_the_limits(bot: Bot, session: RecordingSession) -> None:
    dispatcher = make_dispatcher(FakeRegister(region_set=True))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    for action in ("menu:main", "menu:settings"):
        await dispatcher.feed_update(bot, button_update(ADMIN_ID, action))
        assert buttons_of_last(session)["« Back"] == "fit:open"  # the step before
        assert "Confirm" in buttons_of_last(session)
        await dispatcher.feed_update(bot, button_update(STRANGER_ID, action))
        assert isinstance(session.requests[-1], AnswerCallbackQuery)


async def test_equipment_is_marked_in_settings(bot: Bot, session: RecordingSession) -> None:
    exclusions, equipment = FakeExclusions(), FakeEquipment(asked=False)
    exclusions.keys[1] = []  # a player from before there was equipment is not held up
    dispatcher = make_dispatcher(
        FakeRegister(region_set=True), exclusions=exclusions, equipment=equipment
    )

    async def press(label: str) -> EditMessageText:
        return await tap(dispatcher, bot, session, label)

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    assert "Equipment: none" in ((await press("Settings")).text or "")
    menu = await press("Equipment")
    assert {f"▢ {item.name}" for item in EQUIPMENT} <= buttons(menu).keys()
    await press("« Back")
    assert "▢ Pull-ups" not in await all_limits(press)

    await press("Equipment")
    for label in ("▢ Bike", "▢ Pull-up bar", "✓ Bike"):
        marked = await press(label)
    assert "Pull-up bar" in (marked.text or "")
    assert equipment.keys == {}
    saved = (await press("Confirm")).text or ""
    assert "Equipment saved." in saved
    assert "Equipment: Pull-up bar" in saved
    assert equipment.keys == {1: ["pull_up_bar"]}
    assert {"▢ Pull-ups", "▢ Dead hang"} <= await all_limits(press)

    for action in ("gear:save:999", "gear:save:x", "gear:"):
        await dispatcher.feed_update(bot, button_update(ADMIN_ID, action))
        assert isinstance(session.requests[-1], AnswerCallbackQuery)
    await dispatcher.feed_update(bot, button_update(STRANGER_ID, "gear:save:1"))
    assert equipment.keys == {1: ["pull_up_bar"]}


async def test_fitness_is_answered_in_settings(bot: Bot, session: RecordingSession) -> None:
    exclusions, fitness = FakeExclusions(), FakeFitness(asked=False)
    exclusions.keys[1] = []  # a player from before there were questions is not held up
    dispatcher = make_dispatcher(
        FakeRegister(region_set=True), exclusions=exclusions, fitness=fitness
    )

    async def press(label: str) -> EditMessageText:
        return await tap(dispatcher, bot, session, label)

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    assert "Fitness: not set" in ((await press("Settings")).text or "")
    assert not any("✓" in label for label in buttons(await press("Fitness")))
    await press("More than 25")
    saved = (await press("Less than 5 min")).text or ""
    assert "Your new targets start tomorrow." in saved
    assert "Fitness: strength high, endurance low" in saved
    assert fitness.saved == {1: Fitness(FitnessLevel.HIGH, FitnessLevel.LOW)}

    # The answers so far are marked.
    assert "✓ More than 25" in buttons(await press("Fitness"))
    assert "✓ Less than 5 min" in buttons(await press("10 to 25"))

    for action in ("fit:", "fit:save:low", "fit:save:low:top", "fit:strength:9", "fit:x:low:low"):
        await dispatcher.feed_update(bot, button_update(ADMIN_ID, action))
        assert isinstance(session.requests[-1], AnswerCallbackQuery)
    await dispatcher.feed_update(bot, button_update(STRANGER_ID, "fit:save:low:low"))
    assert fitness.saved == {1: Fitness(FitnessLevel.HIGH, FitnessLevel.LOW)}


async def all_limits(press: Callable[[str], Awaitable[EditMessageText]]) -> set[str]:
    """Every button on the pages of Limits, opened from Settings and closed again."""
    first = page = buttons(await press("Limits"))
    names = set(first)
    while (page := buttons(await press("More ›"))).keys() != first.keys():
        names |= page.keys()
    await press("« Back")
    return names


async def test_every_city_and_task_is_on_some_page(bot: Bot, session: RecordingSession) -> None:
    dispatcher = make_dispatcher(FakeRegister())
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    for region, cities in REGIONS.items():
        shown = buttons(await tap(dispatcher, bot, session, region))
        assert "‹ Earlier" not in shown
        listed = dict(shown)
        while "Later ›" in shown:
            shown = buttons(await tap(dispatcher, bot, session, "Later ›"))
            assert "‹ Earlier" in shown
            listed |= shown
        assert {f"tz:set:{city.timezone}" for city in cities} <= set(listed.values())
        if "‹ Earlier" in shown:
            await tap(dispatcher, bot, session, "‹ Earlier")
        await tap(dispatcher, bot, session, "« Back")

    await tap(dispatcher, bot, session, "Europe")
    await tap(dispatcher, bot, session, "Berlin · 13:05")
    first = buttons(await tap(dispatcher, bot, session, "Confirm"))
    names, page = set(first), first
    while (page := buttons(await tap(dispatcher, bot, session, "More ›"))).keys() != first.keys():
        assert not names >= page.keys()  # always something new, until the first page again
        names |= page.keys()
    assert {f"▢ {task.name}" for task in available_tasks([])} == {n for n in names if n[0] == "▢"}


async def test_marks_survive_turning_the_page(bot: Bot, session: RecordingSession) -> None:
    exclusions = FakeExclusions()
    dispatcher = make_dispatcher(FakeRegister(region_set=True), exclusions=exclusions)
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    for label in ("▢ Squats", "More ›", "▢ Study", "More ›", "More ›"):
        marked = await tap(dispatcher, bot, session, label)
    assert "Marked: 2 of up to 8.\nSquats, Study" in (marked.text or "")
    assert "✕ Squats" in buttons(marked)
    assert exclusions.keys == {}
    await tap(dispatcher, bot, session, "Confirm")
    assert exclusions.keys == {1: ["squats", "study"]}


async def test_buttons_sent_before_there_were_pages_still_work(
    bot: Bot, session: RecordingSession
) -> None:
    dispatcher = make_dispatcher(FakeRegister(region_set=True))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    await dispatcher.feed_update(bot, button_update(ADMIN_ID, "limit:toggle:3"))
    assert {"✕ Push-ups", "✕ Squats", "▢ Walk"} <= buttons_of_last(session).keys()
    await dispatcher.feed_update(bot, button_update(ADMIN_ID, "tz:region:Asia"))
    assert "Later ›" in buttons_of_last(session)
    # A page that does not exist shows one that does.
    for action in ("limit:toggle:99:3", "tz:region:Asia:99", "tz:region:Asia:x"):
        await dispatcher.feed_update(bot, button_update(ADMIN_ID, action))
        assert "« Back" in buttons_of_last(session)


@pytest.mark.parametrize("rank", range(6))
@pytest.mark.parametrize("task", CATALOG, ids=lambda task: task.key)
def test_amounts_and_totals_fit_below_one_message(task: Task, rank: int) -> None:
    task = task.at_rank(rank)
    for done in TaskProgress(task).choices:
        item = TaskProgress(task, done)
        opens = task_action(item, NOW.date())
        for rows in (add_buttons(item, opens), fix_buttons(item, opens)):
            assert len(rows) <= MAX_ROWS
            assert max(len(row) for row in rows) <= MAX_PER_ROW


def test_a_long_choice_keeps_the_smallest_and_the_full_amount() -> None:
    squats = next(task for task in CATALOG if task.key == "squats").at_rank(5)

    def labels(rows: Rows) -> list[str]:
        return [button.label for row in rows[:-1] for button in row]

    item = TaskProgress(squats)
    assert labels(add_buttons(item, "x")) == ["+5", "+15", "+25", "+35", "+45", "+55"]
    assert labels(fix_buttons(item, "x")) == ["0", "10", "20", "30", "40", "50", "55"]


async def test_rest_shields_and_sick_mode(bot: Bot, session: RecordingSession) -> None:
    exclusions, rest_days, clock = FakeExclusions(), FakeRestDays(), FakeClock(NOW)
    exclusions.keys[1] = []
    dispatcher = make_dispatcher(
        FakeRegister(region_set=True), exclusions=exclusions, rest_days=rest_days, clock=clock
    )
    today = NOW.date()

    async def press(label: str) -> str:
        return (await tap(dispatcher, bot, session, label)).text or ""

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    assert "Today: not covered\nRest shields: 2 of 2 left this week" in await press("Rest")
    old_buttons = buttons_of_last(session)
    assert list(old_buttons) == ["Use a rest shield", "Start sick mode", "« Back"]

    assert "Today: rest shield\nRest shields: 1 of 2" in await press("Use a rest shield")
    assert "Streak: 0 days · paused" in await press("« Back")
    assert "Streak: 0 days · paused" in await press("Daily Quest")
    await press("« Back")
    await press("Rest")
    assert "Today: not covered\nRest shields: 2 of 2" in await press("Take back the shield")

    assert "Today: sick mode, until 31 December" in await press("Start sick mode")
    assert list(buttons_of_last(session)) == ["End sick mode", "« Back"]
    assert len(rest_days.days[1]) == 7
    assert "Sick mode: up to 7 days" in await press("End sick mode")
    assert rest_days.days[1] == {}

    # A button in yesterday's message does not cover today.
    clock.advance(timedelta(days=1))
    for label in ("Use a rest shield", "Start sick mode"):
        await dispatcher.feed_update(bot, button_update(ADMIN_ID, old_buttons[label]))
        shown = session.requests[-1]
        assert isinstance(shown, EditMessageText)
        assert "That day is over. Nothing changed." in visible(shown.text)
    assert rest_days.days[1] == {}

    # Strangers stay unanswered, and an unknown button only shows the screen.
    await dispatcher.feed_update(bot, button_update(STRANGER_ID, f"rest:shield:{today}"))
    assert isinstance(session.requests[-1], AnswerCallbackQuery)
    await dispatcher.feed_update(bot, button_update(ADMIN_ID, "rest:nap"))
    assert list(buttons_of_last(session)) == ["Use a rest shield", "Start sick mode", "« Back"]
    assert list(rest_days.days) == [1]


async def test_a_cleared_day_needs_no_shield(bot: Bot, session: RecordingSession) -> None:
    exclusions, progress = FakeExclusions(), FakeProgress()
    exclusions.keys[1] = []
    quest = await assigned_to(exclusions).on(1, NOW.date()) or ()
    progress.done[1, NOW.date()] = {task.key: task.target for task in quest}
    dispatcher = make_dispatcher(
        FakeRegister(region_set=True), exclusions=exclusions, progress=progress
    )
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/quest"))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", "/rest"))
    assert "Today: quest cleared" in sent_texts(session)[-1][1]
    assert list(buttons_of_last(session)) == ["Start sick mode", "« Back"]


async def test_a_promotion_is_announced_once_and_pays_from_the_next_day(
    bot: Bot, session: RecordingSession
) -> None:
    exclusions, awards = FakeExclusions(), FakeAwards()
    penalties, clock = FakePenalties(), FakeClock(NOW)
    exclusions.keys[1] = ["push_ups", "squats"]  # Walk is assigned, as the only physical task
    today = NOW.date()
    tomorrow = today + timedelta(days=1)
    awards.days[1, today - timedelta(days=1)] = [Award("walk", 940)]  # rank D starts at 950
    penalties.due[1, tomorrow] = Penalty("walk", 20)
    dispatcher = make_dispatcher(
        FakeRegister(region_set=True),
        exclusions=exclusions,
        awards=awards,
        penalties=penalties,
        clock=clock,
    )

    async def press(label: str) -> str:
        return (await tap(dispatcher, bot, session, label)).text or ""

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    main = sent_texts(session)[-1][1]
    assert "Player: Purev · Rank E." in main
    assert "Level 5 · 330 of 340 XP" in main
    await press("Daily Quest")
    await press("Walk")
    promoted = await press("+10")
    assert "Level 6 reached.\nRank D reached. From tomorrow: 25% more XP and" in promoted
    assert "higher targets." in promoted
    quest = await press("+10")
    assert "reached" not in quest  # said once
    assert "✓ Walk · 20 min" in quest  # still at the old target
    assert "30 today" in quest  # and without the bonus
    await press("« Back")
    assert "Rank D · 25% more XP\nNext: rank C at level 15\nLevel 6" in await press("Status")

    clock.advance(timedelta(days=1))
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    assert "Clearing it earns 18 XP." in await press("Penalty Quest")
    assert "Penalty lifted. 18 XP earned." in await press("+20")
    await press("« Back")
    assert "Walk · 25 min" in await press("Walk")
    assert "Walk · 20 of 25 min" in await press("+20")
    await press("+5")
    assert awards.days[1, tomorrow][-1] == Award("walk", 37, "vitality")


async def test_clearing_a_penalty_quest(bot: Bot, session: RecordingSession) -> None:
    exclusions, penalties, clock = FakeExclusions(), FakePenalties(), FakeClock(NOW)
    exclusions.keys[1] = []
    today = NOW.date()
    penalties.due[1, today] = Penalty("push_ups", 20)
    awards = FakeAwards()
    dispatcher = make_dispatcher(
        FakeRegister(region_set=True),
        exclusions=exclusions,
        penalties=penalties,
        awards=awards,
        clock=clock,
    )

    async def press(label: str) -> str:
        return (await tap(dispatcher, bot, session, label)).text or ""

    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    assert "Penalty Quest: Push-ups · 20, due today" in sent_texts(session)[-1][1]
    assert buttons_of_last(session)["Penalty Quest"] == "penalty:open"
    quest = await press("Daily Quest")
    assert "🟥 PENALTY QUEST\n▢ Push-ups · 20\nDue today." in quest
    opened = await press("Penalty Quest")
    assert "lose 150 XP.\nThat can cost you your level and rank." in opened
    assert "Clearing it earns 15 XP." in opened
    assert "Stop any exercise that hurts." in opened
    old_button = buttons_of_last(session)["+5"]

    for _ in range(2):  # a double tap counts once
        await dispatcher.feed_update(bot, button_update(ADMIN_ID, old_button))
    assert penalties.due[1, today].done == 5
    assert "Select the correct total" in await press("Fix total")
    assert "Push-ups · 5 of 20" in await press("« Back")
    assert "Penalty lifted. 15 XP earned." in await press("+15")
    quest = await press("« Back")
    assert "🟩 PENALTY QUEST\n✓ Push-ups · 20\nCleared." in quest
    assert "Level 1 · 15 of 50 XP · 15 today" in quest
    assert "Penalty Quest cleared." in await press("« Back")
    assert "Penalty Quest" not in buttons_of_last(session)  # nothing left to do there
    await press("Daily Quest")

    # Opening the screen restores XP that a crash right after recording left behind.
    awards.days.clear()
    await press("Penalty Quest")
    assert "Level 1 · 15 of 50 XP" in await press("« Back")

    # Fixing a mistake takes the XP back, until the penalty is cleared again.
    for label in ("Penalty Quest", "Fix total", "0"):
        await press(label)
    assert "Level 1 · 0 of 50 XP · 0 today" in await press("« Back")
    await press("Penalty Quest")
    await press("+20")

    # A button in yesterday's message does not count for today's penalty.
    clock.advance(timedelta(days=1))
    penalties.due[1, today + timedelta(days=1)] = Penalty("squats", 30)
    await dispatcher.feed_update(bot, button_update(ADMIN_ID, old_button))
    shown = session.requests[-1]
    assert isinstance(shown, EditMessageText)
    assert "That day is over. Nothing changed." in visible(shown.text)
    assert penalties.due[1, today + timedelta(days=1)].done == 0


async def test_rest_hides_a_penalty_and_a_failed_one_is_reported(
    bot: Bot, session: RecordingSession
) -> None:
    exclusions, penalties = FakeExclusions(), FakePenalties()
    rest_days, awards = FakeRestDays(), FakeAwards()
    exclusions.keys[1] = []
    today = NOW.date()
    penalties.due[1, today] = Penalty("push_ups", 20)
    rest_days.days[1] = {today: Cover.SHIELD}
    awards.days[1, today - timedelta(days=2)] = [Award("walk", 1000)]
    awards.taken[1, today - timedelta(days=1)] = 187
    dispatcher = make_dispatcher(
        FakeRegister(region_set=True),
        exclusions=exclusions,
        rest_days=rest_days,
        awards=awards,
        penalties=penalties,
    )
    await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev"))
    for command in ("/start", "/quest"):
        await dispatcher.feed_update(bot, text_update(ADMIN_ID, "Purev", command))
        text = sent_texts(session)[-1][1]
        assert "failed yesterday. 187 XP removed. You fell to level 5 and rank E." in text
        assert "due today" not in text.lower()
        assert "Penalty Quest" not in buttons_of_last(session)
    await dispatcher.feed_update(bot, button_update(ADMIN_ID, "penalty:open"))
    shown = session.requests[-1]
    assert isinstance(shown, EditMessageText)
    assert "No Penalty Quest is due today." in visible(shown.text)

    await dispatcher.feed_update(bot, button_update(STRANGER_ID, "penalty:open"))
    assert isinstance(session.requests[-1], AnswerCallbackQuery)
