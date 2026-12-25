import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise import bootstrap
from rankrise.chat.api import SqlUpdateLog
from rankrise.platform import db
from rankrise.platform.clock import FakeClock
from rankrise.platform.config import Settings

NOW = datetime(2020, 1, 10, tzinfo=UTC)  # long ago, so the real job sees old rows


async def test_an_update_is_claimed_once_per_bot(engine: AsyncEngine) -> None:
    updates = SqlUpdateLog(db.create_session_factory(engine), FakeClock(NOW))
    claims = await asyncio.gather(*(updates.claim(1, 5001) for _ in range(5)))
    assert claims.count(True) == 1
    assert await updates.claim(2, 5001)


async def test_purge_keeps_the_last_seven_days(engine: AsyncEngine) -> None:
    clock = FakeClock(NOW)
    updates = SqlUpdateLog(db.create_session_factory(engine), clock)
    await updates.claim(3, 1)
    clock.advance(timedelta(days=1))
    await updates.claim(3, 2)

    clock.advance(timedelta(days=6, seconds=1))
    await updates.purge()
    assert await updates.claim(3, 1)  # forgotten, so it counts as new
    assert not await updates.claim(3, 2)


async def test_the_worker_job_purges_old_updates(settings: Settings, engine: AsyncEngine) -> None:
    updates = SqlUpdateLog(db.create_session_factory(engine), FakeClock(NOW))
    await updates.claim(4, 1)

    app = bootstrap.job_app(settings)
    async with app.open_async():
        job = app.configure_task("chat:purge_processed_updates")
        job_id = await job.defer_async(timestamp=0)
        await app.run_worker_async(wait=False, install_signal_handlers=False)
        [done] = await app.job_manager.list_jobs_async(id=job_id)

    assert done.status == "succeeded"
    assert await updates.claim(4, 1)
