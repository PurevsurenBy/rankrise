from datetime import date, timedelta

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from rankrise import bootstrap
from rankrise.game.adapters.orm import XpAwardRow
from rankrise.game.api import Lost, TaskResult, build_rest, build_scores
from rankrise.identity.adapters.orm import UserRow
from rankrise.platform import db
from rankrise.platform.clock import SystemClock
from rankrise.platform.config import Settings
from rankrise.quests.adapters.orm import ClosedDaysRow, PenaltyQuestRow
from rankrise.quests.adapters.repository import SqlPenaltyRepository
from rankrise.quests.api import (
    CATALOG,
    build_assigned_tasks,
    build_end_of_day,
    build_penalty_quests,
    build_quest_log,
)
from rankrise.quests.domain.penalty import ClosedDays

MONDAY = date(2026, 12, 21)
DAY = timedelta(days=1)
CLEAR = [TaskResult("walk", "vitality", 20, 20)]  # 60 XP: level 2 with 10 XP
Sessions = async_sessionmaker[AsyncSession]


@pytest.fixture
def sessions(engine: AsyncEngine) -> Sessions:
    return db.create_session_factory(engine)


async def new_player(sessions: Sessions, *, limits_set: bool = True) -> int:
    async with sessions() as session, session.begin():
        user = UserRow(
            display_name="Test",
            timezone="UTC",
            timezone_confirmed=True,
            created_at=SystemClock().now(),
        )
        session.add(user)
    if limits_set:
        await build_assigned_tasks(sessions, build_scores(sessions)).exclude(user.id, ())
    return user.id


async def give_xp(sessions: Sessions, user_id: int, xp: int) -> None:
    async with sessions() as session, session.begin():
        session.add(XpAwardRow(user_id=user_id, day=MONDAY, source="earlier", xp=xp))


async def test_missing_a_quest_and_then_its_penalty(sessions: Sessions) -> None:
    scores = build_scores(sessions)
    penalties = build_penalty_quests(sessions, scores)
    end_of_day = build_end_of_day(sessions, scores)
    player = await new_player(sessions)
    await give_xp(sessions, player, 200)
    tuesday, wednesday, thursday, friday = (MONDAY + days * DAY for days in range(1, 5))

    # The first day is free, whatever the player did.
    await end_of_day.close_until(player, MONDAY)
    await end_of_day.close_until(player, tuesday)
    assert await penalties.on(player, tuesday) is None

    # A cleared day brings no penalty, a missed one does.
    await scores.settle(player, tuesday, CLEAR)
    await end_of_day.close_until(player, wednesday)
    assert await penalties.on(player, wednesday) is None
    await end_of_day.close_until(player, thursday)
    penalty = await penalties.on(player, thursday)
    assert penalty is not None
    assert not await penalties.record(player, thursday, penalty.full + 1)
    assert await penalties.record(player, thursday, penalty.choices[1])
    await end_of_day.close_until(player, thursday)  # the job runs again: progress stays
    progress = await penalties.on(player, thursday)
    assert progress is not None
    assert progress.done == penalty.choices[1]

    # Not finished in time: 150 of the 260 XP are gone, once, and a level with them.
    for _ in range(2):
        await end_of_day.close_until(player, friday)
        await scores.take_penalty_xp(player, thursday)
    profile = await scores.profile(player, friday)
    assert (profile.total_xp, profile.level.number) == (110, 2)
    assert profile.lost == Lost(150, 2, None)

    # Settling keeps the loss. Clearing the penalty costs nothing, though Friday was missed.
    assert (await scores.settle(player, thursday, ())).level.xp == 60
    penalty = await penalties.on(player, friday)
    assert penalty is not None
    assert await penalties.record(player, friday, penalty.full)
    await end_of_day.close_until(player, friday + DAY)
    profile = await scores.profile(player, friday + DAY)
    assert (profile.total_xp, profile.lost) == (110, None)
    assert await penalties.on(player, friday + DAY) is not None

    async with sessions() as session, session.begin():
        await session.execute(delete(UserRow).where(UserRow.id == player))
        for table in (PenaltyQuestRow, ClosedDaysRow):
            query = select(func.count()).select_from(table).where(table.user_id == player)
            assert not await session.scalar(query)


async def test_rest_lifts_and_prevents_penalties(sessions: Sessions) -> None:
    scores, rest = build_scores(sessions), build_rest(sessions)
    penalties = build_penalty_quests(sessions, scores)
    end_of_day = build_end_of_day(sessions, scores)
    player = await new_player(sessions)
    tuesday, wednesday, thursday = (MONDAY + days * DAY for days in range(1, 4))
    await scores.settle(player, MONDAY, CLEAR)
    await end_of_day.close_until(player, MONDAY)

    await end_of_day.close_until(player, wednesday)
    assert await penalties.on(player, wednesday) is not None
    await rest.use_shield(player, wednesday)
    await end_of_day.close_until(player, thursday)
    assert await penalties.on(player, thursday) is None
    assert (await scores.profile(player, thursday)).total_xp == 60
    assert await penalties.on(player, tuesday) is None


async def test_downtime_and_missing_limits_bring_no_penalty(sessions: Sessions) -> None:
    scores = build_scores(sessions)
    penalties = build_penalty_quests(sessions, scores)
    end_of_day = build_end_of_day(sessions, scores)
    player, newcomer = await new_player(sessions), await new_player(sessions, limits_set=False)
    for user_id in (player, newcomer):
        await end_of_day.close_until(user_id, MONDAY)
        await end_of_day.close_until(user_id, MONDAY + 4 * DAY)

    # Only the last missed day still has a day left to make up for it.
    issued = [await penalties.on(player, MONDAY + days * DAY) for days in range(5)]
    assert [penalty is not None for penalty in issued] == [False] * 4 + [True]
    assert await penalties.on(newcomer, MONDAY + 4 * DAY) is None


async def test_a_penalty_the_player_can_no_longer_do_is_replaced(sessions: Sessions) -> None:
    penalties = build_penalty_quests(sessions, build_scores(sessions))
    end_of_day = build_end_of_day(sessions, build_scores(sessions))
    player = await new_player(sessions)
    await end_of_day.close_until(player, MONDAY)
    tuesday, wednesday = MONDAY + DAY, MONDAY + 2 * DAY
    await end_of_day.close_until(player, wednesday)
    assert await penalties.on(player, tuesday) is None

    before = await penalties.on(player, wednesday)
    assert before is not None
    assert await penalties.record(player, wednesday, before.choices[1])
    [excluded] = [task for task in CATALOG if task.key == before.task.key]
    await build_assigned_tasks(sessions, build_scores(sessions)).exclude(player, [excluded])
    after = await penalties.on(player, wednesday)
    assert after is not None
    assert after.task.key != before.task.key
    assert after.done == 0


async def test_targets_follow_the_rank_the_day_started_with(sessions: Sessions) -> None:
    scores = build_scores(sessions)
    quests, penalties = build_quest_log(sessions, scores), build_penalty_quests(sessions, scores)
    player = await new_player(sessions)
    tuesday = MONDAY + DAY
    await build_end_of_day(sessions, scores).close_until(player, MONDAY - DAY)
    await give_xp(sessions, player, 950)  # enough for rank D, but only from Tuesday on
    await build_end_of_day(sessions, scores).close_until(player, tuesday)

    before, after = await quests.on(player, MONDAY), await quests.on(player, tuesday)
    assert before is not None
    assert after is not None
    base = {task.key: task for task in CATALOG}
    assert [item.task for item in before] == [base[item.task.key] for item in before]
    assert [item.task for item in after] == [base[item.task.key].at_rank(1) for item in after]
    # Progress up to the higher target counts, and the Penalty Quest has it too.
    grown = next(item for item in after if item.full > base[item.task.key].target)
    assert await quests.record(player, tuesday, grown.task.key, grown.full)
    assert not await quests.record(player, MONDAY, grown.task.key, grown.full)
    penalty = await penalties.on(player, tuesday)
    assert penalty is not None
    assert penalty.full == base[penalty.task.key].at_rank(1).target


async def test_failing_penalties_costs_the_rank_and_lowers_the_targets(sessions: Sessions) -> None:
    scores = build_scores(sessions)
    quests, penalties = build_quest_log(sessions, scores), build_penalty_quests(sessions, scores)
    end_of_day = build_end_of_day(sessions, scores)
    player = await new_player(sessions)
    await give_xp(sessions, player, 1000)  # 50 above the start of level 6 and rank D
    wednesday, thursday = MONDAY + 2 * DAY, MONDAY + 3 * DAY
    await end_of_day.close_until(player, MONDAY)
    await end_of_day.close_until(player, wednesday)
    assert (await scores.profile(player, wednesday)).level.rank.name == "D"

    await end_of_day.close_until(player, thursday)
    profile = await scores.profile(player, thursday)
    assert (profile.total_xp, profile.level.number, profile.level.rank.name) == (813, 5, "E")
    assert profile.lost == Lost(187, 5, profile.level.rank)
    base = {task.key: task for task in CATALOG}
    quest, penalty = await quests.on(player, thursday), await penalties.on(player, thursday)
    assert quest is not None
    assert penalty is not None
    assert all(item.task == base[item.task.key] for item in quest)
    assert penalty.full == base[penalty.task.key].target

    # It never takes more than there is.
    for days in range(3, 11):
        await scores.take_penalty_xp(player, MONDAY + days * DAY)
    profile = await scores.profile(player, MONDAY + 11 * DAY)
    assert (profile.total_xp, profile.level.number, profile.lost) == (0, 1, None)


async def test_penalties_stop_while_a_player_is_away(sessions: Sessions) -> None:
    scores, rest = build_scores(sessions), build_rest(sessions)
    penalties = build_penalty_quests(sessions, scores)
    end_of_day = build_end_of_day(sessions, scores)
    player = await new_player(sessions)
    await give_xp(sessions, player, 5000)
    await end_of_day.close_until(player, MONDAY)
    # The third day off is covered: it neither counts as missed nor starts the count again.
    await rest.use_shield(player, MONDAY + 3 * DAY)

    async def issued(days: int) -> bool:
        await end_of_day.close_until(player, MONDAY + days * DAY)
        return await penalties.on(player, MONDAY + days * DAY) is not None

    assert [await issued(days) for days in range(2, 9)] == [True, True, False, *[True] * 4]
    left = (await scores.profile(player, MONDAY + 9 * DAY)).total_xp
    assert not await issued(9)  # seven missed days
    after_the_last = (await scores.profile(player, MONDAY + 9 * DAY)).total_xp
    assert after_the_last < left  # the penalty already due still counts
    assert [await issued(days) for days in range(10, 30)] == [False] * 20
    assert (await scores.profile(player, MONDAY + 29 * DAY)).total_xp == after_the_last

    # Back again: one task is enough to be a player like any other, with penalties.
    back = MONDAY + 29 * DAY
    await scores.settle(player, back, [TaskResult("walk", "vitality", 5, 20)])
    assert await issued(30)


async def test_trying_without_a_full_clear_is_not_being_away(sessions: Sessions) -> None:
    scores = build_scores(sessions)
    penalties = build_penalty_quests(sessions, scores)
    end_of_day = build_end_of_day(sessions, scores)
    player = await new_player(sessions)
    await end_of_day.close_until(player, MONDAY)
    for days in range(1, 12):
        day = MONDAY + days * DAY
        await scores.settle(player, day, [TaskResult("walk", "vitality", 5, 20)])
        await end_of_day.close_until(player, day + DAY)
        assert await penalties.on(player, day + DAY) is not None


async def test_the_worker_job_closes_days(settings: Settings, sessions: Sessions) -> None:
    player = await new_player(sessions)
    today = SystemClock().now().date()
    await SqlPenaltyRepository(sessions).close(player, ClosedDays(today - 2 * DAY))

    app = bootstrap.job_app(settings)
    async with app.open_async():
        job_id = await app.configure_task("quests:close_days").defer_async(timestamp=0)
        await app.run_worker_async(wait=False, install_signal_handlers=False)
        [done] = await app.job_manager.list_jobs_async(id=job_id)

    assert done.status == "succeeded"
    penalties = build_penalty_quests(sessions, build_scores(sessions))
    assert await penalties.on(player, today) is not None
