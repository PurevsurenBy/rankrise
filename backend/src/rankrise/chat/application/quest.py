from collections.abc import Collection, Sequence
from datetime import date
from typing import Protocol
from zoneinfo import ZoneInfo

from rankrise.chat.application.navigation import (
    LIMITS,
    MAIN,
    PENALTY,
    QUEST,
    SETTINGS,
    TIMEZONE,
    back,
)
from rankrise.chat.application.region import ask_region
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import (
    MAX_PER_ROW,
    Button,
    Reply,
    Rows,
    in_pages,
    in_pairs,
    in_rows,
    shortened,
)
from rankrise.game.api import Level, Lost, Reached, Settlement, TaskResult
from rankrise.identity.api import PlatformAccount, Player
from rankrise.platform.clock import Clock
from rankrise.quests.api import ACTIVE_TASKS, CATALOG, MAX_EXCLUSIONS, Task, TaskProgress

LIMIT_PREFIX = "limit:"
# limit:toggle:<page>:<marks> shows a page with these marks, for a tap on a task and for
# turning the page. limit:full:<page>:<marks> also says that there is no room for another.
# Buttons sent before there were pages have no <page>; they lead to the first.
TOGGLE = "limit:toggle:"
FULL = "limit:full:"
SAVE = "limit:save:"
# log:<day>:<task> opens a task, and log:<day>:<task>:fix its totals to correct a mistake.
# log:<day>:<task>:<shown>:<total> records a total. A button counts only while the total is
# still the one it was shown with, so a double tap on "+5" does not add 10. The day keeps a
# button in yesterday's message from counting for today. QUEST goes back.
LOG_PREFIX = "log:"
FIX = "fix"


class FindPlayerPort(Protocol):
    async def find(self, account: PlatformAccount) -> Player | None: ...


class AssignedTasksPort(Protocol):
    async def exclusions(self, user_id: int) -> tuple[Task, ...] | None: ...

    async def exclude(self, user_id: int, tasks: Collection[Task]) -> None: ...


class QuestLogPort(Protocol):
    async def on(self, user_id: int, day: date) -> tuple[TaskProgress, ...] | None: ...

    async def record(self, user_id: int, day: date, task_key: str, done: int) -> bool: ...


class PenaltyPort(Protocol):
    async def on(self, user_id: int, day: date) -> TaskProgress | None: ...


class ScoresPort(Protocol):
    async def settle(
        self, user_id: int, today: date, results: Sequence[TaskResult]
    ) -> Settlement: ...


# The unsaved marks travel inside the buttons, as one bit per task id. So the bot
# keeps no state between taps, and a restart does not lose a half-made choice.
def _encode(tasks: Collection[Task]) -> int:
    return sum(1 << task.id for task in tasks)


def _decode(text: str) -> tuple[Task, ...] | None:
    if not text.isdecimal() or int(text) & ~_encode(CATALOG):
        return None
    # A button sent before a task was retired may still carry its mark.
    return tuple(task for task in ACTIVE_TASKS if int(text) >> task.id & 1)


def _task_rows(buttons: Sequence[Button]) -> Rows:
    # Long names would be cut off in half a row.
    wide = [button for button in buttons if len(button.label) > 22]
    return (
        *in_pairs([button for button in buttons if button not in wide]),
        *((button,) for button in wide),
    )


def limit_buttons(excluded: Collection[Task] = (), parent: str = TIMEZONE, page: int = 0) -> Rows:
    """A page of tasks, crossed out if the player cannot do them, and a confirm button.

    In onboarding, the way back leads to the step before: the region.
    """
    marks = _encode(excluded)

    def toggle(task: Task) -> Button:
        if task in excluded:
            return Button(f"✕ {task.name}", f"{TOGGLE}{page}:{_encode({*excluded} - {task})}")
        if len(excluded) >= MAX_EXCLUSIONS:
            return Button(f"▢ {task.name}", f"{FULL}{page}:{marks}")
        return Button(f"▢ {task.name}", f"{TOGGLE}{page}:{_encode({*excluded, task})}")

    pages = in_pages(_task_rows([toggle(task) for task in ACTIVE_TASKS]))
    # After the last page comes the first, so one button reaches them all.
    more = Button("More ›", f"{TOGGLE}{(page + 1) % len(pages)}:{marks}")
    return (*pages[page % len(pages)], (back(parent), Button("Confirm", f"{SAVE}{marks}"), more))


def ask_limits(
    excluded: Collection[Task] = (), parent: str = TIMEZONE, page: int = 0, *, full: bool = False
) -> Reply:
    text = voice.state_limits([task.name for task in excluded], MAX_EXCLUSIONS, full=full)
    return Reply(text, limit_buttons(excluded, parent, page))


def task_action(item: TaskProgress, day: date) -> str:
    return f"{LOG_PREFIX}{day}:{item.task.key}"


def _record_action(item: TaskProgress, opens: str, total: int) -> str:
    return f"{opens}:{item.done}:{total}"


def quest_buttons(quest: Sequence[TaskProgress], day: date, *, penalty: bool = False) -> Rows:
    """One button per task, with a ✓ once it is complete.

    Tasks that are simply done or not change with a single tap, back and forth.
    """
    tasks = _task_rows(
        [
            Button(
                f"✓ {item.task.name}" if item.complete else item.task.name,
                task_action(item, day)
                if item.task.target is not None
                else _record_action(item, task_action(item, day), 0 if item.complete else 1),
            )
            for item in quest
        ]
    )
    # The tasks can take three of the four rows, so the penalty shares the last one.
    extra = (Button("Penalty Quest", PENALTY),) if penalty else ()
    return (*tasks, (*extra, back(MAIN)))


def add_buttons(item: TaskProgress, opens: str) -> Rows:
    """What can still be added, and a way to fix what was.

    `opens` is the action that opens the task. Its other actions start with it.
    """
    amounts = [
        Button(f"+{total - item.done}", _record_action(item, opens, total))
        for total in shortened([total for total in item.choices if total > item.done])
    ]
    fix = [Button("Fix total", f"{opens}:{FIX}")] if item.done else []
    return (*in_rows(amounts, MAX_PER_ROW), (*fix, back(QUEST)))


def fix_buttons(item: TaskProgress, opens: str) -> Rows:
    totals = [
        Button(str(total), _record_action(item, opens, total)) for total in shortened(item.choices)
    ]
    return (*in_rows(totals, MAX_PER_ROW), (back(opens),))


def local_day(player: Player, clock: Clock) -> date:
    return clock.now().astimezone(ZoneInfo(player.timezone)).date()


def level_line(level: Level, xp_today: int | None = None) -> str:
    return voice.level_line(level.number, level.xp, level.xp_to_next, xp_today)


def lost_notices(lost: Lost | None) -> list[str]:
    if lost is None:
        return []
    rank = None if lost.rank is None else lost.rank.name
    return [voice.penalty_failed(lost.xp, lost.level, rank)]


def penalty_lines(
    penalty: TaskProgress | None, lost: Lost | None, *, block: bool = False
) -> list[str]:
    """What yesterday's Penalty Quest cost if it failed, and the one due today.

    The one due today is a single line, or a block of its own.
    """
    lines = lost_notices(lost)
    if penalty is not None:
        show = voice.penalty_block if block else voice.penalty_line
        lines.append(show(penalty.summary, complete=penalty.complete))
    return lines


def reached_notices(reached: Reached | None) -> list[str]:
    if reached is None:
        return []
    notices = [voice.level_reached(reached.level)]
    if reached.rank is not None:
        notices.append(voice.rank_reached(reached.rank.name, reached.rank.bonus))
    return notices


class QuestMenu:
    """/quest shows and records the day's tasks; /limits marks what the player cannot do.

    Both ask for the player's region first: without it their day has no start or end.
    """

    def __init__(
        self,
        players: FindPlayerPort,
        tasks: AssignedTasksPort,
        log: QuestLogPort,
        scores: ScoresPort,
        penalties: PenaltyPort,
        clock: Clock,
    ) -> None:
        self._players = players
        self._tasks = tasks
        self._log = log
        self._scores = scores
        self._penalties = penalties
        self._clock = clock

    async def is_ready(self, player: Player) -> bool:
        """Whether the player has said what they cannot do."""
        return await self._tasks.exclusions(player.user_id) is not None

    async def show(self, account: PlatformAccount) -> Reply | None:
        """The current quest, or what onboarding still needs. None to stay silent (not a player)."""
        player = await self._players.find(account)
        if player is None:
            return None
        if not player.timezone_confirmed:
            return ask_region()
        return await self._quest(player)

    async def open_limits(self, account: PlatformAccount) -> Reply | None:
        player = await self._players.find(account)
        if player is None:
            return None
        if not player.timezone_confirmed:
            return ask_region()
        return await self._limits(player)

    async def press_limit(self, account: PlatformAccount, action: str) -> Reply | None:
        """What the menu becomes after a button, or None if there is nothing to change."""
        player = await self._players.find(account)
        if player is None:
            return None
        if not player.timezone_confirmed:
            return ask_region()
        if action == LIMITS:
            return await self._limits(player)
        rest, _, marks = action.rpartition(":")
        excluded = _decode(marks)
        if excluded is None or len(excluded) > MAX_EXCLUSIONS:
            return None
        if action.startswith(SAVE):
            await self._tasks.exclude(player.user_id, excluded)
            return await self._quest(player)
        page = rest.rpartition(":")[2]
        return await self._limits(
            player,
            excluded,
            int(page) if page.isdecimal() else 0,
            full=action.startswith(FULL),
        )

    async def press_task(self, account: PlatformAccount, action: str) -> Reply | None:
        """Open a task, add to it, fix its total, or go back to the quest."""
        player = await self._players.find(account)
        if player is None:
            return None
        if not player.timezone_confirmed:
            return ask_region()
        if action == QUEST:
            return await self._quest(player)
        today = local_day(player, self._clock)
        day, _, rest = action.removeprefix(LOG_PREFIX).partition(":")
        key, _, choice = rest.partition(":")
        quest = await self._log.on(player.user_id, today) or ()
        item = next((item for item in quest if item.task.key == key), None)
        if day != str(today) or item is None:
            return await self._quest(player, voice.QUEST_CHANGED)
        if not choice:
            return self._task(item, today)
        if choice == FIX:
            return Reply(voice.fix_total(item.summary), fix_buttons(item, task_action(item, today)))
        shown, _, total = choice.partition(":")
        if shown == str(item.done):
            if not total.isdecimal() or not await self._log.record(
                player.user_id, today, key, int(total)
            ):
                return await self._quest(player, voice.QUEST_CHANGED)
            item = TaskProgress(item.task, int(total))
        if item.task.target is None or item.complete:
            return await self._quest(player)
        # Stay on an unfinished task, to add more or fix a mistake.
        quest = await self._log.on(player.user_id, today) or ()
        settlement = await self._settle(player, today, quest)
        return self._task(item, today, reached_notices(settlement.reached))

    @staticmethod
    def _task(item: TaskProgress, today: date, notices: Sequence[str] = ()) -> Reply:
        text = voice.add_progress(item.summary, complete=item.complete, notices=notices)
        return Reply(text, add_buttons(item, task_action(item, today)))

    async def _settle(
        self, player: Player, today: date, quest: Sequence[TaskProgress]
    ) -> Settlement:
        results = [
            TaskResult(item.task.key, item.task.stat, item.done, item.full) for item in quest
        ]
        return await self._scores.settle(player.user_id, today, results)

    async def _quest(self, player: Player, notice: str | None = None) -> Reply:
        today = local_day(player, self._clock)
        quest = await self._log.on(player.user_id, today)
        if quest is None:
            return ask_limits()
        # Settling here too repairs XP that a crash right after recording left behind.
        settlement = await self._settle(player, today, quest)
        penalty = None if settlement.covered else await self._penalties.on(player.user_id, today)
        text = voice.daily_quest(
            [(item.summary, item.complete) for item in quest],
            physical=any(item.task.physical for item in quest),
            level=level_line(settlement.level, settlement.xp_today),
            streak=settlement.streak,
            paused=settlement.paused,
            penalty=penalty_lines(penalty, settlement.lost, block=True),
            notices=[*([notice] if notice else []), *reached_notices(settlement.reached)],
        )
        return Reply(text, quest_buttons(quest, today, penalty=penalty is not None))

    async def _limits(
        self,
        player: Player,
        marked: Collection[Task] | None = None,
        page: int = 0,
        *,
        full: bool = False,
    ) -> Reply:
        """The limits menu with the unsaved marks, or with the saved ones."""
        saved = await self._tasks.exclusions(player.user_id)
        parent = TIMEZONE if saved is None else SETTINGS
        return ask_limits((saved or ()) if marked is None else marked, parent, page, full=full)
