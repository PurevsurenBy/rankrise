from rankrise.chat.application.navigation import PENALTY, QUEST, REST, SETTINGS, STATUS
from rankrise.chat.application.quest import (
    FindPlayerPort,
    PenaltyPort,
    QuestLogPort,
    level_line,
    local_day,
    penalty_lines,
)
from rankrise.chat.application.region import ask_region
from rankrise.chat.application.setup import AssignedTasksPort, next_step
from rankrise.chat.application.status import ProfilePort
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply
from rankrise.identity.api import PlatformAccount, Player
from rankrise.platform.clock import Clock


class MainMenu:
    """Where everything starts once onboarding is complete."""

    def __init__(
        self,
        players: FindPlayerPort,
        tasks: AssignedTasksPort,
        log: QuestLogPort,
        scores: ProfilePort,
        penalties: PenaltyPort,
        build: voice.BuildInfo,
        clock: Clock,
    ) -> None:
        self._players = players
        self._tasks = tasks
        self._log = log
        self._scores = scores
        self._penalties = penalties
        self._build = build
        self._clock = clock

    async def show(self, account: PlatformAccount) -> Reply | None:
        """The menu, or what onboarding still needs. None to stay silent (not a player)."""
        player = await self._players.find(account)
        return None if player is None else await self.of(player)

    async def of(self, player: Player) -> Reply:
        if not player.timezone_confirmed:
            return ask_region()
        today = local_day(player, self._clock)
        quest = await self._log.on(player.user_id, today)
        if quest is None:
            return (await next_step(self._tasks, player.user_id)).reply
        profile = await self._scores.profile(player.user_id, today)
        penalty = None if profile.covered else await self._penalties.on(player.user_id, today)
        text = voice.main_menu(
            player.display_name,
            complete=sum(item.complete for item in quest),
            tasks=len(quest),
            rank=profile.level.rank.name,
            level=level_line(profile.level),
            streak=profile.streak,
            paused=profile.paused,
            penalty=penalty_lines(penalty, profile.lost),
            build=self._build,
        )
        due = penalty is not None and not penalty.complete
        rows = (
            (Button("Daily Quest", QUEST), *([Button("Penalty Quest", PENALTY)] if due else [])),
            (Button("Status", STATUS), Button("Rest", REST), Button("Settings", SETTINGS)),
        )
        return Reply(text, rows)
