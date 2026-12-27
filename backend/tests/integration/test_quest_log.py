from datetime import date, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise.game.api import build_scores
from rankrise.identity.adapters.orm import UserRow
from rankrise.platform import db
from rankrise.platform.clock import SystemClock
from rankrise.quests.adapters.orm import TaskProgressRow
from rankrise.quests.api import CATALOG, build_assigned_tasks, build_quest_log

MONDAY = date(2026, 12, 21)


async def test_recording_correcting_and_deleting_progress(engine: AsyncEngine) -> None:
    sessions = db.create_session_factory(engine)
    scores = build_scores(sessions)
    tasks, quests = build_assigned_tasks(sessions, scores), build_quest_log(sessions, scores)
    async with sessions() as session, session.begin():
        users = [
            UserRow(display_name=name, timezone="UTC", created_at=SystemClock().now())
            for name in ("Anna", "Ben")
        ]
        session.add_all(users)
    anna, ben = (user.id for user in users)

    assert await quests.on(anna, MONDAY) is None
    assert not await quests.record(anna, MONDAY, "walk", 5)
    for user_id in (anna, ben):
        await tasks.exclude(user_id, ())
    quest = await quests.on(anna, MONDAY)
    assert quest is not None
    first = quest[0]

    async def done(user_id: int, day: date) -> list[int]:
        return [item.done for item in await quests.on(user_id, day) or ()]

    assert await quests.record(anna, MONDAY, first.task.key, first.full)
    assert await quests.record(anna, MONDAY, first.task.key, first.full)  # a double tap
    assert await done(anna, MONDAY) == [first.full, 0, 0, 0]
    assert await done(anna, MONDAY + timedelta(days=1)) == [0, 0, 0, 0]
    assert await done(ben, MONDAY) == [0, 0, 0, 0]
    assert await quests.record(anna, MONDAY, first.task.key, 0)  # a correction
    assert await done(anna, MONDAY) == [0, 0, 0, 0]

    assigned = {item.task.key for item in quest}
    other = next(task for task in CATALOG if task.key not in assigned)
    assert not await quests.record(anna, MONDAY, other.key, 0)
    assert not await quests.record(anna, MONDAY, first.task.key, first.full + 1)
    assert not await quests.record(anna, MONDAY, first.task.key, -1)

    async with sessions() as session, session.begin():
        await session.execute(delete(UserRow).where(UserRow.id == anna))
        assert not await session.scalar(
            select(func.count()).select_from(TaskProgressRow).where(TaskProgressRow.user_id == anna)
        )
