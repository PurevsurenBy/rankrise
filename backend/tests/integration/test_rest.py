from datetime import date, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise.game.api import Cover, TaskResult, build_rest, build_scores
from rankrise.identity.adapters.orm import UserRow
from rankrise.platform import db
from rankrise.platform.clock import SystemClock

MONDAY = date(2026, 12, 21)
DAY = timedelta(days=1)
CLEAR = [TaskResult("walk", "vitality", 20, 20)]


async def test_shields_and_sick_mode_keep_the_streak(engine: AsyncEngine) -> None:
    sessions = db.create_session_factory(engine)
    rest, scores = build_rest(sessions), build_scores(sessions)
    async with sessions() as session, session.begin():
        users = [
            UserRow(display_name=name, timezone="UTC", created_at=SystemClock().now())
            for name in ("Anna", "Ben")
        ]
        session.add_all(users)
    anna, ben = (user.id for user in users)
    await scores.settle(anna, MONDAY, CLEAR)

    tuesday = MONDAY + DAY
    for _ in range(2):  # a double tap spends one shield
        await rest.use_shield(anna, tuesday)
    assert (await rest.status(anna, tuesday)).shields_left == 1
    profile = await scores.profile(anna, tuesday)
    assert (profile.streak, profile.paused) == (1, True)
    await rest.take_back_shield(anna, tuesday)
    status = await rest.status(anna, tuesday)
    assert (status.cover, status.shields_left) == (None, 2)

    # Sick mode gives back a shield used the same day.
    await rest.use_shield(anna, tuesday)
    await rest.start_sick_mode(anna, tuesday)
    status = await rest.status(anna, tuesday)
    assert (status.cover, status.shields_left) == (Cover.SICK, 2)
    assert status.sick_until == tuesday + 6 * DAY
    friday = MONDAY + 4 * DAY
    assert (await scores.profile(anna, friday)).streak == 1
    await rest.take_back_shield(anna, friday)  # not a shield: nothing happens
    await rest.end_sick_mode(anna, friday)
    status = await rest.status(anna, friday)
    assert (status.cover, status.sick_days_left) == (None, 4)
    settled = await scores.settle(anna, friday, CLEAR)
    assert (settled.streak, settled.paused) == (2, False)

    assert (await rest.status(ben, tuesday)).cover is None
    async with sessions() as session, session.begin():
        await session.execute(delete(UserRow).where(UserRow.id == anna))
    assert (await rest.status(anna, tuesday)).cover is None
