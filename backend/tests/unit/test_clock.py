from datetime import UTC, datetime, timedelta, timezone

import pytest

from rankrise.platform.clock import FakeClock, SystemClock

START = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def test_system_clock_returns_aware_utc() -> None:
    now = SystemClock().now()
    assert now.tzinfo is UTC
    assert abs(now - datetime.now(UTC)) < timedelta(seconds=5)


def test_fake_clock_is_frozen_until_advanced() -> None:
    clock = FakeClock(START)
    assert clock.now() == START
    clock.advance(timedelta(days=1, hours=2))
    assert clock.now() == START + timedelta(days=1, hours=2)


def test_fake_clock_never_goes_backwards() -> None:
    with pytest.raises(ValueError, match="forward"):
        FakeClock(START).advance(timedelta(seconds=-1))


def test_fake_clock_rejects_naive_start() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        FakeClock(datetime(2026, 1, 1))  # noqa: DTZ001


def test_fake_clock_normalises_to_utc() -> None:
    plus_eight = timezone(timedelta(hours=8))
    clock = FakeClock(datetime(2026, 12, 20, 20, 0, tzinfo=plus_eight))
    assert clock.now() == START
    assert clock.now().tzinfo is UTC


def test_unfrozen_fake_clock_is_real_time_plus_offset() -> None:
    clock = FakeClock(offset=timedelta(days=3))
    expected = datetime.now(UTC) + timedelta(days=3)
    assert abs(clock.now() - expected) < timedelta(seconds=5)
