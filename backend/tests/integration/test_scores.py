import asyncio
from datetime import date, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise.game.api import TaskResult, build_scores
from rankrise.identity.adapters.orm import UserRow
from rankrise.platform import db
from rankrise.platform.clock import SystemClock

TODAY = date(2026, 12, 25)
DONE = [TaskResult("walk", "vitality", 20, 20), TaskResult("journal", "spirit", 1, 1)]
HALF = [TaskResult("walk", "vitality", 10, 20), TaskResult("journal", "spirit", 0, 1)]


async def test_settling_repeating_correcting_and_deleting(engine: AsyncEngine) -> None:
    sessions = db.create_session_factory(engine)
    scores = build_scores(sessions)
    async with sessions() as session, session.begin():
        users = [
            UserRow(display_name=name, timezone="UTC", created_at=SystemClock().now())
            for name in ("Anna", "Ben")
        ]
        session.add_all(users)
    anna, ben = (user.id for user in users)
    assert (await scores.profile(anna, TODAY)).total_xp == 0

    # Several updates of one player can be handled at the same time.
    settled = await asyncio.gather(*(scores.settle(anna, TODAY, DONE) for _ in range(5)))
    assert [settlement.leveled_up for settlement in settled].count(True) == 1
    assert {(s.xp_today, s.level.number) for s in settled} == {(90, 2)}

    tomorrow = await scores.settle(anna, TODAY + timedelta(days=1), HALF)
    assert (tomorrow.xp_today, tomorrow.level.xp, tomorrow.leveled_up) == (15, 55, False)
    profile = await scores.profile(anna, TODAY)
    assert profile.total_xp == 105
    assert profile.stats == {"vitality": 1, "spirit": 1, "focus": 1}
    assert (await scores.profile(ben, TODAY)).total_xp == 0

    assert profile.streak == 1
    assert tomorrow.streak == 1  # not cleared, but not over either
    both = await scores.settle(anna, TODAY + timedelta(days=1), DONE)
    assert both.streak == 2
    await scores.settle(anna, TODAY + timedelta(days=1), HALF)

    corrected = await scores.settle(anna, TODAY, HALF)
    assert (corrected.level.number, corrected.leveled_up, corrected.streak) == (1, False, 0)
    assert (await scores.profile(anna, TODAY)).stats == {}

    async with sessions() as session, session.begin():
        await session.execute(delete(UserRow).where(UserRow.id == anna))
    assert (await scores.profile(anna, TODAY)).total_xp == 0


async def test_a_cleared_penalty_earns_xp_next_to_the_daily_quest(engine: AsyncEngine) -> None:
    sessions = db.create_session_factory(engine)
    scores = build_scores(sessions)
    async with sessions() as session, session.begin():
        user = UserRow(display_name="Test", timezone="UTC", created_at=SystemClock().now())
        session.add(user)

    await scores.settle(user.id, TODAY, [TaskResult("walk", "vitality", 20, 20), HALF[1]])
    assert await scores.settle_penalty(user.id, TODAY, cleared=True) is None
    assert await scores.settle_penalty(user.id, TODAY, cleared=True) is None  # counts once
    settled = await scores.settle(user.id, TODAY, HALF)  # leaves the penalty's XP alone
    assert (settled.xp_today, settled.level.xp) == (30, 30)
    assert (await scores.profile(user.id, TODAY)).stats == {}

    await scores.settle_penalty(user.id, TODAY, cleared=False)
    assert (await scores.profile(user.id, TODAY)).total_xp == 15
    await scores.settle(user.id, TODAY - timedelta(days=1), DONE[:1])  # 60 XP: 75 in all
    await scores.settle(user.id, TODAY - timedelta(days=1), [TaskResult("walk", "v", 10, 20)])
    await scores.settle(user.id, TODAY - timedelta(days=2), [TaskResult("walk", "v", 10, 20)])
    reached = await scores.settle_penalty(user.id, TODAY, cleared=True)  # 45 and 15 more
    assert reached is not None
    assert (reached.number, reached.xp) == (2, 10)
