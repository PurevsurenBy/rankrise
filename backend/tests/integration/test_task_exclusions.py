from datetime import date

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise.game.api import build_scores
from rankrise.identity.adapters.orm import UserRow
from rankrise.platform import db
from rankrise.platform.clock import SystemClock
from rankrise.quests.api import CATALOG, build_assigned_tasks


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

    await tasks.exclude(user.id, CATALOG[3::-1])
    assert await tasks.exclusions(user.id) == CATALOG[:4]

    async with sessions() as session, session.begin():
        await session.execute(delete(UserRow).where(UserRow.id == user.id))
    assert await tasks.exclusions(user.id) is None
