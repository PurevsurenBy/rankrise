import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise import bootstrap, cli
from rankrise.platform import db, dev_clock, heartbeat
from rankrise.platform.clock import FakeClock, SystemClock
from rankrise.platform.config import Settings, get_settings


async def test_heartbeat_job_runs_on_the_worker_and_pings(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    pings: list[str] = []
    monkeypatch.setattr(heartbeat, "ping", pings.append)
    monkeypatch.setenv("HC_PING_HEARTBEAT", "https://hc-ping.com/test-uuid")
    get_settings.cache_clear()

    app = bootstrap.job_app(settings)
    async with app.open_async():
        job_id = await app.configure_task("platform:heartbeat").defer_async(timestamp=0)
        await app.run_worker_async(wait=False, install_signal_handlers=False)
        [job] = await app.job_manager.list_jobs_async(id=job_id)
        heartbeats = list(await app.job_manager.list_jobs_async(task="platform:heartbeat"))

    assert job.status == "succeeded"
    # On start the worker also defers the periodic run, so the 5-minute schedule is registered.
    assert len(heartbeats) >= 2
    assert all(h.status == "succeeded" for h in heartbeats)
    assert set(pings) == {"https://hc-ping.com/test-uuid"}


async def test_dev_clock_offset_is_shared_through_the_database(
    settings: Settings, engine: AsyncEngine
) -> None:
    before = await dev_clock.load_offset(engine)

    assert await dev_clock.advance(engine, timedelta(days=1)) == before + timedelta(days=1)
    with pytest.raises(ValueError, match="forward"):
        await dev_clock.advance(engine, timedelta())
    assert await dev_clock.load_offset(engine) == before + timedelta(days=1)

    clock = await bootstrap.build_clock(settings, engine)
    assert isinstance(clock, FakeClock)
    assert clock.now() - datetime.now(UTC) > before + timedelta(hours=23)


async def test_outside_dev_the_bot_uses_the_system_clock(
    settings: Settings, engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENV", "prod")
    get_settings.cache_clear()
    assert isinstance(await bootstrap.build_clock(get_settings(), engine), SystemClock)


def offset(database_url: str) -> timedelta:
    async def load() -> timedelta:
        engine = db.create_engine(database_url)
        try:
            return await dev_clock.load_offset(engine)
        finally:
            await engine.dispose()

    return asyncio.run(load())


def test_advance_day_command_moves_the_clock(settings: Settings) -> None:
    """Sync on purpose: the command runs its own event loop, as it does from a shell."""
    before = offset(settings.database_url)
    assert cli.run(["dev", "advance-day", "--days", "2"]) == 0
    assert offset(settings.database_url) == before + timedelta(days=2)
