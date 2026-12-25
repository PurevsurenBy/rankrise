from collections.abc import Mapping
from datetime import date
from typing import Protocol

from rankrise.quests.application.tasks import AssignedTasks
from rankrise.quests.domain.progress import TaskProgress


class ProgressRepository(Protocol):
    async def load(self, user_id: int, day: date) -> Mapping[str, int]:
        """The recorded amount per task key."""
        ...

    async def save(self, user_id: int, day: date, task_key: str, done: int) -> None:
        """Set the day's total for a task, replacing an earlier one."""
        ...


class QuestLog:
    """A player's Daily Quest with the progress they recorded."""

    def __init__(self, tasks: AssignedTasks, repository: ProgressRepository) -> None:
        self._tasks = tasks
        self._repository = repository

    async def on(self, user_id: int, day: date) -> tuple[TaskProgress, ...] | None:
        """The quest of the player's local day, or None before they have stated their limits."""
        tasks = await self._tasks.on(user_id, day)
        if tasks is None:
            return None
        done = await self._repository.load(user_id, day)
        return tuple(TaskProgress(task, done.get(task.key, 0)) for task in tasks)

    async def record(self, user_id: int, day: date, task_key: str, done: int) -> bool:
        """Set the day's total for a task. False if the task or the amount does not fit the quest.

        A total instead of an increment: recording it twice changes nothing, and a mistake
        is corrected by recording the right one.
        """
        quest = await self.on(user_id, day) or ()
        if not any(item.task.key == task_key and done in item.choices for item in quest):
            return False
        await self._repository.save(user_id, day, task_key, done)
        return True
