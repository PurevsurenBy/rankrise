"""Days off that do not break the streak. Numbers are tunable (game design)."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

SHIELDS_PER_WEEK = 2
SICK_DAYS = 7


class Cover(StrEnum):
    """Why a day is covered. Stored in the database: never change the values."""

    SHIELD = "shield"
    SICK = "sick"


@dataclass(frozen=True, slots=True)
class RestStatus:
    """What covers today, and what the player can still use."""

    cover: Cover | None
    cleared: bool
    shields_left: int  # this week
    sick_days_left: int  # including today
    sick_until: date | None  # the last day, while sick mode is on

    @property
    def can_use_shield(self) -> bool:
        return self.cover is None and not self.cleared and self.shields_left > 0

    @property
    def can_start_sick_mode(self) -> bool:
        return self.cover is not Cover.SICK and self.sick_days_left > 0


def rest_status(
    covered: Mapping[date, Cover], cleared: Collection[date], today: date
) -> RestStatus:
    week = today.isocalendar()[:2]
    shields = [day for day, cover in covered.items() if cover is Cover.SHIELD]
    # Sick days are counted since the last full clear, so ending sick mode too early, or
    # by mistake, does not take away the days that are left.
    last_clear = max((day for day in cleared if day <= today), default=date.min)
    sick_days = [
        day for day, cover in covered.items() if cover is Cover.SICK and last_clear < day < today
    ]
    sick_until = None
    day = today
    while covered.get(day) is Cover.SICK:
        sick_until = day
        day += timedelta(days=1)
    return RestStatus(
        cover=covered.get(today),
        cleared=today in cleared,
        shields_left=SHIELDS_PER_WEEK - sum(day.isocalendar()[:2] == week for day in shields),
        sick_days_left=max(0, SICK_DAYS - len(sick_days)),
        sick_until=sick_until,
    )
