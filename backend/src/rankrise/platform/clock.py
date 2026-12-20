from datetime import UTC, datetime, timedelta
from typing import Protocol


class Clock(Protocol):
    """The only way application code reads the current time (docs/plan.md, Decisions)."""

    def now(self) -> datetime:
        """Current time as an aware UTC datetime."""
        ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FakeClock:
    """A clock for tests: frozen at a given time, and moved only by `advance`."""

    def __init__(self, frozen_at: datetime) -> None:
        if frozen_at.tzinfo is None:
            raise ValueError("frozen_at must be timezone-aware")
        self._now = frozen_at.astimezone(UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        if delta < timedelta():
            raise ValueError("the clock only moves forward")
        self._now += delta
