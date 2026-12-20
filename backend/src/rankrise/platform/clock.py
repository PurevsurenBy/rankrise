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
    """A clock that only moves forward when told to.

    Frozen at `frozen_at` in tests. Without it, real time plus `offset`: the dev
    clock, whose offset `rankrise dev advance-day` stores in the database.
    """

    def __init__(
        self, frozen_at: datetime | None = None, *, offset: timedelta = timedelta()
    ) -> None:
        if frozen_at is not None and frozen_at.tzinfo is None:
            raise ValueError("frozen_at must be timezone-aware")
        self._frozen_at = frozen_at
        self.offset = offset

    def now(self) -> datetime:
        base = self._frozen_at if self._frozen_at is not None else datetime.now(UTC)
        return (base + self.offset).astimezone(UTC)

    def advance(self, delta: timedelta) -> None:
        if delta < timedelta():
            raise ValueError("the clock only moves forward")
        self.offset += delta
