from datetime import date, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise.game.api import build_scores
from rankrise.identity.adapters.orm import UserRow
from rankrise.platform import db
from rankrise.platform.clock import SystemClock
from rankrise.quests.adapters.repository import SqlWeekRepository
from rankrise.quests.api import (
    EQUIPMENT,
    Fitness,
    FitnessLevel,
    build_assigned_tasks,
    build_end_of_day,
    build_penalty_quests,
)
from rankrise.quests.domain.assignment import available_tasks

BASIC = available_tasks(())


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

    await tasks.exclude(user.id, BASIC[3::-1])
    assert await tasks.exclusions(user.id) == BASIC[:4]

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
    began_with = {"walk": 10, "water": 6, "study": 25, "reading": 15}
    assert await weeks.begin(user.id, monday, began_with) == began_with
    assert await weeks.begin(user.id, monday, {"squats": 30}) == began_with

    for days in (0, 6):
        week = await tasks.on(user.id, monday + timedelta(days=days))
        assert {task.key: task.target for task in week or ()} == began_with
    following = await tasks.on(user.id, monday + timedelta(days=7))
    assert following is not None
    assert set(following) <= set(BASIC)
    saved = await weeks.load(user.id, monday + timedelta(days=7))
    assert saved == {task.key: task.target for task in BASIC}


async def test_equipment_brings_its_tasks_with_the_next_week(engine: AsyncEngine) -> None:
    sessions = db.create_session_factory(engine)
    scores = build_scores(sessions)
    tasks, penalties = (
        build_assigned_tasks(sessions, scores),
        build_penalty_quests(sessions, scores),
    )
    async with sessions() as session, session.begin():
        user = UserRow(display_name="Test", timezone="UTC", created_at=SystemClock().now())
        session.add(user)
    monday, week = date(2026, 12, 21), timedelta(days=7)
    # Only pull-ups and dead hangs are left as physical tasks, so every quest has one of them.
    bodyweight = [task for task in BASIC if task.physical]
    [bar] = [item for item in EQUIPMENT if item.key == "pull_up_bar"]
    assert await tasks.equipment(user.id) is None
    await tasks.equip(user.id, [])
    assert await tasks.equipment(user.id) == ()
    await tasks.exclude(user.id, bodyweight)
    before = await tasks.on(user.id, monday)
    assert before is not None
    assert not any(task.physical for task in before)

    await tasks.equip(user.id, [bar])
    assert await tasks.equipment(user.id) == (bar,)
    assert await tasks.exclusions(user.id) == tuple(bodyweight)
    assert await tasks.on(user.id, monday + timedelta(days=6)) == before
    after = await tasks.on(user.id, monday + week)
    assert after is not None
    [exercise] = [task for task in after if task.physical]
    assert exercise.equipment == bar.key

    # A missed day brings a Penalty Quest with the bar. Without the bar, both change at once.
    end_of_day = build_end_of_day(sessions, scores)
    today = monday + week + timedelta(days=2)
    await end_of_day.close_until(user.id, monday + week)
    await end_of_day.close_until(user.id, today)
    penalty = await penalties.on(user.id, today)
    assert penalty is not None
    assert penalty.task.equipment == bar.key
    await tasks.equip(user.id, [])
    penalty, quest = await penalties.on(user.id, today), await tasks.on(user.id, today)
    assert penalty is not None
    assert not penalty.task.physical
    assert quest is not None
    assert len(quest) == 4
    assert not any(task.equipment for task in quest)

    # With more equipment they can exclude more, even every task this week is made of.
    await tasks.equip(user.id, EQUIPMENT)
    await tasks.exclude(user.id, BASIC)
    first_week = await tasks.on(user.id, monday)
    assert first_week is not None
    assert len(first_week) == 4
    assert not any(task.physical for task in first_week)

    async with sessions() as session, session.begin():
        await session.execute(delete(UserRow).where(UserRow.id == user.id))
    assert await tasks.equipment(user.id) is None


async def test_fitness_sets_the_targets_of_the_next_week(engine: AsyncEngine) -> None:
    sessions = db.create_session_factory(engine)
    tasks = build_assigned_tasks(sessions, build_scores(sessions))
    async with sessions() as session, session.begin():
        user = UserRow(display_name="Test", timezone="UTC", created_at=SystemClock().now())
        session.add(user)
    monday, week = date(2026, 12, 21), timedelta(days=7)
    # Push-ups are left as the only physical task, so every quest has them.
    await tasks.exclude(user.id, [t for t in BASIC if t.physical and t.key != "push_ups"])

    async def push_ups(day: date) -> int:
        [target] = [t.target for t in await tasks.on(user.id, day) or () if t.key == "push_ups"]
        return target

    assert await tasks.fitness(user.id) is None
    assert await push_ups(monday) == 20
    easy = Fitness(FitnessLevel.LOW, FitnessLevel.HIGH)
    await tasks.set_fitness(user.id, easy)
    assert await tasks.fitness(user.id) == easy
    assert await push_ups(monday + timedelta(days=6)) == 20  # a quest never changes midweek
    assert await push_ups(monday + week) == 10
    await tasks.set_fitness(user.id, Fitness(FitnessLevel.HIGH, FitnessLevel.LOW))
    assert await push_ups(monday + week) == 10
    assert await push_ups(monday + 2 * week) == 30

    async with sessions() as session, session.begin():
        await session.execute(delete(UserRow).where(UserRow.id == user.id))
    assert await tasks.fitness(user.id) is None
