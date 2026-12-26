from collections.abc import Awaitable, Callable
from datetime import date
from typing import Protocol
from zoneinfo import ZoneInfo

from rankrise.chat.application.navigation import PENALTY
from rankrise.chat.application.quest import PenaltyPort
from rankrise.chat.application.status import ProfilePort
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply
from rankrise.game.api import PENALTY_CLEAR_XP
from rankrise.identity.api import PlatformAccount, Player
from rankrise.platform.clock import Clock

# The bot stays quiet outside these local hours (game design, Quiet hours).
MORNING = 7
NIGHT = 22


class SentReminders(Protocol):
    async def claim(self, user_id: int, day: date) -> bool:
        """Record the day's reminder. False if it was recorded before."""
        ...

    async def release(self, user_id: int, day: date) -> None: ...


class PenaltyReminder:
    """Tells a player in the morning that a Penalty Quest is due, once a day."""

    def __init__(
        self,
        penalties: PenaltyPort,
        scores: ProfilePort,
        sent: SentReminders,
        send: Callable[[PlatformAccount, Reply], Awaitable[None]],
        clock: Clock,
    ) -> None:
        self._penalties = penalties
        self._scores = scores
        self._sent = sent
        self._send = send
        self._clock = clock

    async def remind(self, player: Player, account: PlatformAccount) -> None:
        now = self._clock.now().astimezone(ZoneInfo(player.timezone))
        if not MORNING <= now.hour < NIGHT:
            return
        today = now.date()
        penalty = await self._penalties.on(player.user_id, today)
        if penalty is None or penalty.complete:
            return
        profile = await self._scores.profile(player.user_id, today)
        # Claimed before sending: a crash can lose a reminder, but never repeat it.
        if profile.covered or not await self._sent.claim(player.user_id, today):
            return
        text = voice.penalty_quest(
            penalty.summary,
            complete=False,
            physical=penalty.task.physical,
            xp=PENALTY_CLEAR_XP,
            notices=[voice.penalty_failed(profile.xp_lost)] if profile.xp_lost else [],
        )
        try:
            await self._send(account, Reply(text, ((Button("Open Penalty Quest", PENALTY),),)))
        except Exception:
            await self._sent.release(player.user_id, today)  # the next run tries again
            raise
