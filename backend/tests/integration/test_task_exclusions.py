from datetime import date, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise.game.api import build_scores
from rankrise.identity.adapters.orm import UserRow
from rankrise.platform import db
from rankrise.platform.clock import SystemClock
from rankrise.quests.adapters.repository import SqlWeekRepository
from rankrise.quests.api import ACTIVE_TASKS, build_assigned_tasks


async def test_saving_replacing_and_deleting_exclusions(engine: AsyncEngine) -> None:
    sessions = db.create_session_factory(engine)
    tasks = build_assigned_tasks(sessions, build_scores(sessions))
    today = date(2026, 12, 25)
    async with sessions() as session, session.begin():
        user = UserRow(display_name="Test", timezone="UTC", created_at=SystemClock().now())
        session.add(user)

    assert await tasks.exclusions(user.id) is None
    assert await tasks.on(user.id, today) is None

    await tasks.exclude(user.id, ())  # "I can do everything" is an answer too
    assert await tasks.exclusions(user.id) == ()
    before = await tasks.on(user.id, today)
    assert before is not None

    await tasks.exclude(user.id, before[:1])
    after = await tasks.on(user.id, today)
    assert after is not None
    assert before[0] not in after
    await tasks.exclude(user.id, ())  # marked by mistake: the same tasks come back
    assert await tasks.on(user.id, today) == before

    await tasks.exclude(user.id, ACTIVE_TASKS[3::-1])
    assert await tasks.exclusions(user.id) == ACTIVE_TASKS[:4]

    async with sessions() as session, session.begin():
        await session.execute(delete(UserRow).where(UserRow.id == user.id))
    assert await tasks.exclusions(user.id) is None


async def test_a_change_of_the_catalog_waits_for_the_next_week(engine: AsyncEngine) -> None:
    sessions = db.create_session_factory(engine)
    tasks, weeks = (
        build_assigned_tasks(sessions, build_scores(sessions)),
        SqlWeekRepository(sessions),
    )
    async with sessions() as session, session.begin():
        user = UserRow(display_name="Test", timezone="UTC", created_at=SystemClock().now())
        session.add(user)
    await tasks.exclude(user.id, ())
    monday = date(2026, 12, 21)

    # This week began with a shorter list and an easier walk.
    began_with = {"walk": 10, "water": 6, "journal": None, "reading": 15}
    assert await weeks.begin(user.id, monday, began_with) == began_with
    assert await weeks.begin(user.id, monday, {"squats": 30}) == began_with

    for days in (0, 6):
        week = await tasks.on(user.id, monday + timedelta(days=days))
        assert {task.key: task.target for task in week or ()} == began_with
    following = await tasks.on(user.id, monday + timedelta(days=7))
    assert following is not None
    assert set(following) <= set(ACTIVE_TASKS)
    saved = await weeks.load(user.id, monday + timedelta(days=7))
    assert saved == {task.key: task.target for task in ACTIVE_TASKS}
