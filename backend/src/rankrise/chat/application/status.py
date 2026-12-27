from datetime import date
from typing import Protocol

from rankrise.chat.application.navigation import MAIN, back
from rankrise.chat.application.quest import FindPlayerPort, level_line, local_day
from rankrise.chat.application.region import ask_region
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Reply
from rankrise.game.api import Profile, rank_after
from rankrise.identity.api import PlatformAccount
from rankrise.platform.clock import Clock
from rankrise.quests.api import Stat


class ProfilePort(Protocol):
    async def profile(self, user_id: int, today: date) -> Profile: ...


class StatusMenu:
    """/status on any platform: rank, level, XP, streak and stats."""

    def __init__(self, players: FindPlayerPort, scores: ProfilePort, clock: Clock) -> None:
        self._players = players
        self._scores = scores
        self._clock = clock

    async def show(self, account: PlatformAccount) -> Reply | None:
        """The player's status, or None to stay silent (not a player)."""
        player = await self._players.find(account)
        if player is None:
            return None
        if not player.timezone_confirmed:
            return ask_region()
        profile = await self._scores.profile(player.user_id, local_day(player, self._clock))
        stats = [(stat.value.capitalize(), profile.stats.get(stat, 0)) for stat in Stat]
        rank = profile.level.rank
        following = rank_after(rank)
        text = voice.status(
            player.display_name,
            voice.rank_lines(
                rank.name,
                rank.bonus,
                None if following is None else (following.name, following.from_level),
            ),
            level_line(profile.level),
            profile.total_xp,
            stats,
            streak=profile.streak,
            paused=profile.paused,
        )
        return Reply(text, ((back(MAIN),),))
