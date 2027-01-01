"""What decides a player's tasks and targets: their equipment, fitness and limits.

New players answer these after the region; later they are all under Settings.
"""

from collections.abc import Collection, Mapping, Sequence
from typing import NamedTuple, Protocol

from rankrise.chat.application.navigation import (
    EQUIPMENT_MENU,
    FITNESS,
    SETTINGS,
    TIMEZONE,
    back,
)
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply, Rows, in_pages, in_pairs
from rankrise.quests.api import (
    ACTIVE_TASKS,
    CATALOG,
    EQUIPMENT,
    Equipment,
    Fitness,
    FitnessLevel,
    Task,
    max_exclusions,
)

LIMIT_PREFIX = "limit:"
# limit:toggle:<page>:<marks> shows a page with these marks, for a tap on a task and for
# turning the page. limit:full:<page>:<marks> also says that there is no room for another.
# Buttons sent before there were pages have no <page>; they lead to the first.
TOGGLE = "limit:toggle:"
FULL = "limit:full:"
SAVE = "limit:save:"
# The same for equipment, which has no limit.
EQUIPMENT_PREFIX = "gear:"
TOGGLE_EQUIPMENT = "gear:toggle:"
SAVE_EQUIPMENT = "gear:save:"
# fit:strength:<level> leads to the second question, and fit:save:<strength>:<endurance>
# answers both.
FITNESS_PREFIX = "fit:"
STRENGTH = "fit:strength:"
SAVE_FITNESS = "fit:save:"

PUSH_UPS = {
    FitnessLevel.LOW: "Fewer than 10",
    FitnessLevel.MEDIUM: "10 to 25",
    FitnessLevel.HIGH: "More than 25",
}
RUNNING = {
    FitnessLevel.LOW: "Less than 5 min",
    FitnessLevel.MEDIUM: "5 to 20 min",
    FitnessLevel.HIGH: "More than 20 min",
}


class AssignedTasksPort(Protocol):
    async def equipment(self, user_id: int) -> tuple[Equipment, ...] | None: ...

    async def equip(self, user_id: int, equipment: Collection[Equipment]) -> None: ...

    async def fitness(self, user_id: int) -> Fitness | None: ...

    async def set_fitness(self, user_id: int, fitness: Fitness) -> None: ...

    async def available(self, user_id: int) -> tuple[Task, ...]: ...

    async def exclusions(self, user_id: int) -> tuple[Task, ...] | None: ...

    async def exclude(self, user_id: int, tasks: Collection[Task]) -> None: ...


# The unsaved marks travel inside the buttons, as one bit per id. So the bot
# keeps no state between taps, and a restart does not lose a half-made choice.
def _encode(marked: Collection[Task] | Collection[Equipment]) -> int:
    return sum(1 << item.id for item in marked)


def decode_tasks(text: str) -> tuple[Task, ...] | None:
    if not text.isdecimal() or int(text) & ~_encode(CATALOG):
        return None
    # A button sent before a task was retired may still carry its mark.
    return tuple(task for task in ACTIVE_TASKS if int(text) >> task.id & 1)


def decode_equipment(text: str) -> tuple[Equipment, ...] | None:
    if not text.isdecimal() or int(text) & ~_encode(EQUIPMENT):
        return None
    return tuple(item for item in EQUIPMENT if int(text) >> item.id & 1)


def _menu(items: Rows, page: int, parent: str, save: str, turn: str, marks: int) -> Rows:
    """A page of items to mark, and a last row to go back, confirm or turn the page."""
    pages = in_pages(items)
    # After the last page comes the first, so one button reaches them all.
    more = Button("More ›", f"{turn}{(page + 1) % len(pages)}:{marks}")
    way = (back(parent), Button("Confirm", f"{save}{marks}"))
    return (*pages[page % len(pages)], way if len(pages) == 1 else (*way, more))


def equipment_menu(owned: Collection[Equipment], parent: str, page: int = 0) -> Reply:
    def toggle(item: Equipment) -> Button:
        mark = "✓" if item in owned else "▢"
        return Button(
            f"{mark} {item.name}", f"{TOGGLE_EQUIPMENT}{page}:{_encode({*owned} ^ {item})}"
        )

    items = in_pairs([toggle(item) for item in EQUIPMENT])
    rows = _menu(items, page, parent, SAVE_EQUIPMENT, TOGGLE_EQUIPMENT, _encode(owned))
    return Reply(voice.state_equipment([item.name for item in owned]), rows)


def _answers(labels: Mapping[FitnessLevel, str], action: str, current: FitnessLevel | None) -> Rows:
    return tuple(
        (Button(f"✓ {label}" if level is current else label, f"{action}{level}"),)
        for level, label in labels.items()
    )


def strength_question(saved: Fitness | None, parent: str) -> Reply:
    answers = _answers(PUSH_UPS, STRENGTH, saved.strength if saved else None)
    return Reply(voice.fitness_question(1, voice.ASK_STRENGTH), (*answers, (back(parent),)))


def endurance_question(strength: FitnessLevel, saved: Fitness | None) -> Reply:
    action = f"{SAVE_FITNESS}{strength}:"
    answers = _answers(RUNNING, action, saved.endurance if saved else None)
    return Reply(voice.fitness_question(2, voice.ASK_ENDURANCE), (*answers, (back(FITNESS),)))


def limits_menu(
    available: Sequence[Task],
    excluded: Collection[Task],
    parent: str,
    page: int = 0,
    *,
    full: bool = False,
) -> Reply:
    """The tasks a player has the equipment for, crossed out if they cannot do them."""
    marks, allowed = _encode(excluded), max_exclusions(available)

    def toggle(task: Task) -> Button:
        if task in excluded:
            return Button(f"✕ {task.name}", f"{TOGGLE}{page}:{_encode({*excluded} - {task})}")
        if len(excluded) >= allowed:
            return Button(f"▢ {task.name}", f"{FULL}{page}:{marks}")
        return Button(f"▢ {task.name}", f"{TOGGLE}{page}:{_encode({*excluded, task})}")

    rows = _menu(task_rows([toggle(task) for task in available]), page, parent, SAVE, TOGGLE, marks)
    text = voice.state_limits([task.name for task in excluded], allowed, full=full)
    return Reply(text, rows)


def task_rows(buttons: Sequence[Button]) -> Rows:
    # Long names would be cut off in half a row.
    wide = [button for button in buttons if len(button.label) > 22]
    return (
        *in_pairs([button for button in buttons if button not in wide]),
        *((button,) for button in wide),
    )


async def is_ready(tasks: AssignedTasksPort, user_id: int) -> bool:
    """Whether the player has answered everything a quest depends on."""
    return await tasks.exclusions(user_id) is not None


class Step(NamedTuple):
    """A part of onboarding. A message that says something else too needs only the instruction."""

    instruction: str
    reply: Reply


async def equipment_step(tasks: AssignedTasksPort, user_id: int) -> Step:
    owned = await tasks.equipment(user_id) or ()
    return Step(voice.STATE_EQUIPMENT, equipment_menu(owned, TIMEZONE))


async def next_step(tasks: AssignedTasksPort, user_id: int) -> Step:
    """What a player who is not ready has to answer next, once the region is known."""
    if await tasks.equipment(user_id) is None:
        return await equipment_step(tasks, user_id)
    if await tasks.fitness(user_id) is None:
        return Step(voice.ASK_STRENGTH, strength_question(None, EQUIPMENT_MENU))
    return Step(voice.STATE_LIMITS, limits_menu(await tasks.available(user_id), (), FITNESS))


async def parent_of_equipment(tasks: AssignedTasksPort, user_id: int) -> str:
    """In onboarding, the way back leads to the step before."""
    return SETTINGS if await is_ready(tasks, user_id) else TIMEZONE


async def parent_of_fitness(tasks: AssignedTasksPort, user_id: int) -> str:
    return SETTINGS if await is_ready(tasks, user_id) else EQUIPMENT_MENU


async def parent_of_limits(tasks: AssignedTasksPort, user_id: int) -> str:
    return SETTINGS if await is_ready(tasks, user_id) else FITNESS
