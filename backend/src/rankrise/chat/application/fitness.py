from rankrise.chat.application.navigation import FITNESS
from rankrise.chat.application.quest import FindPlayerPort
from rankrise.chat.application.region import ask_region
from rankrise.chat.application.settings import SettingsMenu
from rankrise.chat.application.setup import (
    SAVE_FITNESS,
    STRENGTH,
    AssignedTasksPort,
    endurance_question,
    is_ready,
    next_step,
    parent_of_fitness,
    strength_question,
)
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Reply
from rankrise.identity.api import PlatformAccount
from rankrise.quests.api import Fitness, FitnessLevel


class FitnessMenu:
    """Asks two questions about the player's fitness, which set their exercise targets."""

    def __init__(
        self, players: FindPlayerPort, tasks: AssignedTasksPort, settings_menu: SettingsMenu
    ) -> None:
        self._players = players
        self._tasks = tasks
        self._settings_menu = settings_menu

    async def press(self, account: PlatformAccount, action: str = FITNESS) -> Reply | None:
        """What the menu becomes after a button, or None if there is nothing to change."""
        player = await self._players.find(account)
        if player is None:
            return None
        if not player.timezone_confirmed:
            return ask_region()
        saved = await self._tasks.fitness(player.user_id)
        if action == FITNESS:
            return strength_question(saved, await parent_of_fitness(self._tasks, player.user_id))
        try:
            if action.startswith(STRENGTH):
                return endurance_question(FitnessLevel(action.removeprefix(STRENGTH)), saved)
            strength, endurance = action.removeprefix(SAVE_FITNESS).split(":")
            fitness = Fitness(FitnessLevel(strength), FitnessLevel(endurance))
        except ValueError:
            return None
        await self._tasks.set_fitness(player.user_id, fitness)
        if await is_ready(self._tasks, player.user_id):
            return await self._settings_menu.show(account, voice.FITNESS_SAVED)
        # Onboarding goes straight on to the player's limits.
        return (await next_step(self._tasks, player.user_id)).reply
