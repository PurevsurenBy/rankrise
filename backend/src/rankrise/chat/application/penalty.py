from collections.abc import Sequence
from datetime import date
from typing import Protocol

from rankrise.chat.application.navigation import PENALTY, QUEST, back
from rankrise.chat.application.quest import (
    FIX,
    FindPlayerPort,
    PenaltyPort,
    add_buttons,
    fix_buttons,
    local_day,
    reached_notices,
)
from rankrise.chat.application.region import ask_region
from rankrise.chat.application.status import ProfilePort
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Reply
from rankrise.game.api import Profile, Reached
from rankrise.identity.api import PlatformAccount, Player
from rankrise.platform.clock import Clock
from rankrise.quests.api import TaskProgress

# penalty:<day> shows the Penalty Quest, penalty:<day>:fix its totals, and
# penalty:<day>:<shown>:<total> records one, just like the buttons of a daily task.
PREFIX = "penalty:"


class RecordPenaltyPort(PenaltyPort, Protocol):
    async def record(self, user_id: int, day: date, done: int) -> bool: ...


class PenaltyScoresPort(ProfilePort, Protocol):
    async def settle_penalty(
        self, user_id: int, today: date, *, cleared: bool
    ) -> Reached | None: ...


class PenaltyMenu:
    """The Penalty Quest, below the Daily Quest."""

    def __init__(
        self,
        players: FindPlayerPort,
        penalties: RecordPenaltyPort,
        scores: PenaltyScoresPort,
        clock: Clock,
    ) -> None:
        self._players = players
        self._penalties = penalties
        self._scores = scores
        self._clock = clock

    async def press(self, account: PlatformAccount, action: str) -> Reply | None:
        """Open the screen, add to the task or fix its total. None to stay silent."""
        player = await self._players.find(account)
        if player is None:
            return None
        if not player.timezone_confirmed:
            return ask_region()
        today = local_day(player, self._clock)
        item = await self._penalties.on(player.user_id, today)
        profile = await self._scores.profile(player.user_id, today)
        # Rest lifts a penalty that is due the same day.
        if item is None or profile.covered:
            return Reply(voice.no_penalty(), ((back(QUEST),),))
        if action == PENALTY:
            return await self._settled(player, item, today, profile)
        day, _, choice = action.removeprefix(PREFIX).partition(":")
        if day != str(today):
            return self._show(item, today, profile, [voice.DAY_OVER])
        if choice == FIX:
            text = voice.fix_total(item.summary, title=voice.PENALTY_QUEST)
            return Reply(text, fix_buttons(item, f"{PREFIX}{today}"))
        shown, _, total = choice.partition(":")
        if (
            shown == str(item.done)
            and total.isdecimal()
            and await self._penalties.record(player.user_id, today, int(total))
        ):
            item = TaskProgress(item.task, int(total))
        return await self._settled(player, item, today, profile)

    async def _settled(
        self, player: Player, item: TaskProgress, today: date, profile: Profile
    ) -> Reply:
        # Also when nothing was recorded: it repairs XP that a crash left behind.
        reached = await self._scores.settle_penalty(player.user_id, today, cleared=item.complete)
        return self._show(item, today, profile, reached_notices(reached))

    @staticmethod
    def _show(
        item: TaskProgress, today: date, profile: Profile, notices: Sequence[str] = ()
    ) -> Reply:
        text = voice.penalty_quest(
            item.summary,
            complete=item.complete,
            physical=item.task.physical,
            clear_xp=profile.penalty_clear_xp,
            fail_xp=profile.penalty_fail_xp,
            notices=notices,
        )
        return Reply(text, add_buttons(item, f"{PREFIX}{today}"))
