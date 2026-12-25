from collections.abc import Collection
from datetime import date, timedelta

DAY = timedelta(days=1)


def streak(cleared: Collection[date], today: date) -> int:
    """Consecutive days with a full clear. Today counts once cleared, but cannot break it yet."""
    day = today if today in cleared else today - DAY
    length = 0
    while day in cleared:
        length += 1
        day -= DAY
    return length
