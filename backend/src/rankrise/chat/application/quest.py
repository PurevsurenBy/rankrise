from collections.abc import Collection
from datetime import date
from typing import Protocol
from zoneinfo import ZoneInfo

from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply, Rows, in_pairs
from rankrise.identity.api import PlatformAccount, Player
from rankrise.platform.clock import Clock
from rankrise.quests.api import CATALOG, MAX_EXCLUSIONS, Task

ACTION_PREFIX = "limit:"
TOGGLE = "limit:toggle:"
SAVE = "limit:save:"


class FindPlayerPort(Protocol):
    async def find(self, account: PlatformAccount) -> Player | None: ...


class AssignedTasksPort(Protocol):
    async def exclusions(self, user_id: int) -> tuple[Task, ...] | None: ...

    async def exclude(self, user_id: int, tasks: Collection[Task]) -> None: ...

    async def on(self, user_id: int, day: date) -> tuple[Task, ...] | None: ...


# The unsaved marks travel inside the buttons, as one bit per catalog task. So the bot
# keeps no state between taps, and a restart does not lose a half-made choice.
def _encode(tasks: Collection[Task]) -> int:
    return sum(1 << index for index, task in enumerate(CATALOG) if task in tasks)


def _decode(text: str) -> tuple[Task, ...] | None:
    if not text.isdecimal() or int(text) >= 1 << len(CATALOG):
        return None
    return tuple(task for index, task in enumerate(CATALOG) if int(text) >> index & 1)


def limit_buttons(excluded: Collection[Task] = ()) -> Rows:
    """Every task, crossed out if the player cannot do it, and a confirm button."""
    toggles = [
        Button(
            f"{'✕' if task in excluded else '▢'} {task.name}",
            f"{TOGGLE}{_encode({*excluded} ^ {task})}",
        )
        for task in CATALOG
    ]
    # Long names would be cut off in half a row.
    wide = [toggle for toggle in toggles if len(toggle.label) > 22]
    return (
        *in_pairs([toggle for toggle in toggles if toggle not in wide]),
        *((toggle,) for toggle in wide),
        (Button("Confirm", f"{SAVE}{_encode(excluded)}"),),
    )


class QuestMenu:
    """/quest shows the assigned tasks; /limits marks what the player cannot do."""

    def __init__(self, players: FindPlayerPort, tasks: AssignedTasksPort, clock: Clock) -> None:
        self._players = players
        self._tasks = tasks
        self._clock = clock

    async def is_ready(self, player: Player) -> bool:
        """Whether the player has said what they cannot do."""
        return await self._tasks.exclusions(player.user_id) is not None

    async def show(self, account: PlatformAccount) -> Reply | None:
        """The current quest, or first the limits. None to stay silent (not a player)."""
        player = await self._players.find(account)
        return None if player is None else await self._quest(player)

    async def open_limits(self, account: PlatformAccount) -> Reply | None:
        player = await self._players.find(account)
        if player is None:
            return None
        return self._limits(await self._tasks.exclusions(player.user_id) or ())

    async def press(self, account: PlatformAccount, action: str) -> Reply | None:
        """What the menu becomes after a button, or None if there is nothing to change."""
        player = await self._players.find(account)
        excluded = _decode(action.rpartition(":")[2])
        if player is None or excluded is None or len(excluded) > MAX_EXCLUSIONS:
            return None
        if not action.startswith(SAVE):
            return self._limits(excluded)
        await self._tasks.exclude(player.user_id, excluded)
        return await self._quest(player)

    async def _quest(self, player: Player) -> Reply:
        today = self._clock.now().astimezone(ZoneInfo(player.timezone)).date()
        tasks = await self._tasks.on(player.user_id, today)
        if tasks is None:
            return self._limits(())
        physical = any(task.physical for task in tasks)
        return Reply(voice.quest_assigned([task.goal for task in tasks], physical=physical))

    @staticmethod
    def _limits(excluded: Collection[Task]) -> Reply:
        text = voice.state_limits(len(excluded), MAX_EXCLUSIONS)
        return Reply(text, limit_buttons(excluded))
