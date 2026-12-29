import asyncio
from datetime import date, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise.game.adapters.orm import XpAwardRow
from rankrise.game.api import Reached, TaskResult, build_scores
from rankrise.identity.adapters.orm import UserRow
from rankrise.platform import db
from rankrise.platform.clock import SystemClock

TODAY = date(2026, 12, 25)
DONE = [TaskResult("walk", "vitality", 20, 20), TaskResult("meditation", "spirit", 1, 1)]
HALF = [TaskResult("walk", "vitality", 10, 20), TaskResult("meditation", "spirit", 0, 1)]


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
    assert [settlement.reached for settlement in settled].count(Reached(2, None)) == 1
    assert {(s.xp_today, s.level.number) for s in settled} == {(90, 2)}

    tomorrow = await scores.settle(anna, TODAY + timedelta(days=1), HALF)
    assert (tomorrow.xp_today, tomorrow.level.xp, tomorrow.reached) == (15, 55, None)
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
    assert (corrected.level.number, corrected.reached, corrected.streak) == (1, None, 0)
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
    assert reached == Reached(2, None)
    assert (await scores.profile(user.id, TODAY)).level.xp == 10


async def test_a_new_rank_earns_more_from_the_next_day(engine: AsyncEngine) -> None:
    sessions = db.create_session_factory(engine)
    scores = build_scores(sessions)
    yesterday, tomorrow = TODAY - timedelta(days=1), TODAY + timedelta(days=1)
    async with sessions() as session, session.begin():
        user = UserRow(display_name="Test", timezone="UTC", created_at=SystemClock().now())
        session.add(user)
        await session.flush()
        # Level 6, which brings rank D, starts at 950 XP.
        session.add(XpAwardRow(user_id=user.id, day=yesterday, source="walk", xp=900))

    promoted = await scores.settle(user.id, TODAY, DONE)
    assert promoted.reached is not None
    assert promoted.reached.rank is not None
    assert (promoted.reached.level, promoted.reached.rank.name) == (6, "D")
    # The rest of the day keeps earning what its first task did.
    again = await scores.settle(user.id, TODAY, DONE)
    assert (again.xp_today, again.reached, again.level.rank.name) == (90, None, "D")
    profile = await scores.profile(user.id, TODAY)
    assert (profile.penalty_clear_xp, profile.penalty_fail_xp) == (15, 150)
    # A corrected mistake takes a promotion of the same day back.
    assert (await scores.settle(user.id, TODAY, HALF)).level.rank.name == "E"
    await scores.settle(user.id, TODAY, DONE)

    assert (await scores.settle(user.id, tomorrow, DONE)).xp_today == 3 * 37
    profile = await scores.profile(user.id, tomorrow)
    assert (profile.penalty_clear_xp, profile.penalty_fail_xp) == (18, 187)
    await scores.settle_penalty(user.id, tomorrow, cleared=True)
    assert (await scores.profile(user.id, tomorrow)).total_xp == 900 + 90 + 3 * 37 + 18
