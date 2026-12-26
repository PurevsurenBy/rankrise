from collections.abc import Collection
from datetime import date, timedelta

DAY = timedelta(days=1)


def streak(cleared: Collection[date], covered: Collection[date], today: date) -> int:
    """Days with a full clear, without a missed day between them.

    Today counts once cleared, but cannot break the streak yet. Covered days (rest) are
    skipped, unless they were cleared anyway.
    """
    day = today if today in cleared else today - DAY
    length = 0
    while day in cleared or day in covered:
        length += day in cleared
        day -= DAY
    return length
