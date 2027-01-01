from rankrise.chat.application.navigation import EQUIPMENT_MENU
from rankrise.chat.application.quest import FindPlayerPort
from rankrise.chat.application.region import ask_region
from rankrise.chat.application.settings import SettingsMenu
from rankrise.chat.application.setup import (
    SAVE_EQUIPMENT,
    AssignedTasksPort,
    decode_equipment,
    equipment_menu,
    is_ready,
    next_step,
    parent_of_equipment,
)
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Reply
from rankrise.identity.api import PlatformAccount


class EquipmentMenu:
    """Marks what a player has at home, so that they get tasks that need it."""

    def __init__(
        self, players: FindPlayerPort, tasks: AssignedTasksPort, settings_menu: SettingsMenu
    ) -> None:
        self._players = players
        self._tasks = tasks
        self._settings_menu = settings_menu

    async def press(self, account: PlatformAccount, action: str = EQUIPMENT_MENU) -> Reply | None:
        """What the menu becomes after a button, or None if there is nothing to change."""
        player = await self._players.find(account)
        if player is None:
            return None
        if not player.timezone_confirmed:
            return ask_region()
        parent = await parent_of_equipment(self._tasks, player.user_id)
        if action == EQUIPMENT_MENU:
            return equipment_menu(await self._tasks.equipment(player.user_id) or (), parent)
        rest, _, marks = action.rpartition(":")
        owned = decode_equipment(marks)
        if owned is None:
            return None
        if not action.startswith(SAVE_EQUIPMENT):
            page = rest.rpartition(":")[2]
            return equipment_menu(owned, parent, int(page) if page.isdecimal() else 0)
        await self._tasks.equip(player.user_id, owned)
        if await is_ready(self._tasks, player.user_id):
            return await self._settings_menu.show(account, voice.EQUIPMENT_SAVED)
        # Onboarding goes straight on to the player's fitness.
        return (await next_step(self._tasks, player.user_id)).reply
