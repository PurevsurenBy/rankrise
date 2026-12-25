from typing import Protocol

from rankrise.chat.application.quest import BACK, FindPlayerPort, level_line
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply
from rankrise.game.api import Profile
from rankrise.identity.api import PlatformAccount
from rankrise.quests.api import Stat


class ProfilePort(Protocol):
    async def profile(self, user_id: int) -> Profile: ...


class StatusMenu:
    """/status on any platform: level, XP and stats."""

    def __init__(self, players: FindPlayerPort, scores: ProfilePort) -> None:
        self._players = players
        self._scores = scores

    async def show(self, account: PlatformAccount) -> Reply | None:
        """The player's status, or None to stay silent (not a player)."""
        player = await self._players.find(account)
        if player is None:
            return None
        profile = await self._scores.profile(player.user_id)
        stats = [(stat.value.capitalize(), profile.stats.get(stat, 0)) for stat in Stat]
        text = voice.status(player.display_name, level_line(profile.level), profile.total_xp, stats)
        return Reply(text, ((Button("« Daily Quest", BACK),),))
