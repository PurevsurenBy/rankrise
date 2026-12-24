from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise.identity.api import (
    PlatformAccount,
    Provider,
    build_player_settings,
    build_register_player,
)
from rankrise.platform import db
from rankrise.platform.clock import FakeClock


async def test_timezone_changes_for_one_player_only(engine: AsyncEngine) -> None:
    sessions = db.create_session_factory(engine)
    settings = build_player_settings(sessions)
    anna, ben, stranger = (
        PlatformAccount(Provider.TELEGRAM, external_id) for external_id in ("660001", "660002", "0")
    )
    register = build_register_player(
        sessions, FakeClock(datetime(2026, 12, 25, tzinfo=UTC)), "UTC", frozenset({anna, ben})
    )
    await register(anna, "Anna")
    await register(ben, "Ben")

    updated = await settings.set_timezone(anna, "Asia/Ulaanbaatar")
    assert updated is not None
    assert updated == await settings.find(anna)
    assert (updated.timezone, updated.timezone_confirmed) == ("Asia/Ulaanbaatar", True)
    other = await settings.find(ben)
    assert other is not None
    assert (other.timezone, other.timezone_confirmed) == ("UTC", False)
    assert await settings.set_timezone(stranger, "Asia/Ulaanbaatar") is None
