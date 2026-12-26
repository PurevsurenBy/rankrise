from datetime import date, timedelta

from rankrise.game.domain.rest import Cover, rest_status
from rankrise.game.domain.streaks import streak

FRIDAY = date(2026, 12, 25)
SHIELD, SICK = Cover.SHIELD, Cover.SICK


def ago(days: int) -> date:
    return FRIDAY - timedelta(days=days)


def test_covered_days_are_skipped_but_cleared_ones_count() -> None:
    assert streak({ago(3), ago(1)}, {ago(2)}, FRIDAY) == 2
    assert streak({ago(3)}, {ago(2), ago(1), FRIDAY}, FRIDAY) == 1
    assert streak({ago(3), ago(2), ago(1)}, {ago(2)}, FRIDAY) == 3  # covered, cleared anyway
    assert streak({ago(3)}, {ago(1)}, FRIDAY) == 0  # the day before was missed
    assert streak(set(), {ago(1), FRIDAY}, FRIDAY) == 0


def test_two_shields_a_week_that_return_on_monday() -> None:
    covered = {ago(4): SHIELD, ago(5): SHIELD}  # this Monday and last Sunday
    status = rest_status(covered, set(), FRIDAY)
    assert status.shields_left == 1
    assert status.can_use_shield

    status = rest_status({**covered, ago(1): SHIELD}, set(), FRIDAY)
    assert status.shields_left == 0
    assert not status.can_use_shield
    assert rest_status({**covered, ago(1): SHIELD}, set(), date(2026, 12, 28)).shields_left == 2


def test_a_cleared_or_covered_day_needs_no_shield() -> None:
    assert not rest_status({}, {FRIDAY}, FRIDAY).can_use_shield
    assert not rest_status({FRIDAY: SHIELD}, set(), FRIDAY).can_use_shield
    assert not rest_status({FRIDAY: SICK}, set(), FRIDAY).can_use_shield


def test_sick_mode_has_seven_days_between_full_clears() -> None:
    fresh = rest_status({}, set(), FRIDAY)
    assert (fresh.sick_days_left, fresh.sick_until) == (7, None)

    # Ended after three days: the other four are still there.
    three = {ago(days): SICK for days in (3, 2, 1)}
    assert rest_status(three, {ago(9)}, FRIDAY).sick_days_left == 4
    seven = {ago(days): SICK for days in range(1, 8)}
    assert not rest_status(seven, {ago(8)}, FRIDAY).can_start_sick_mode
    assert rest_status(seven, {FRIDAY}, FRIDAY).sick_days_left == 7

    active = rest_status({ago(-days): SICK for days in range(3)}, set(), FRIDAY)
    assert active.sick_until == ago(-2)
    assert not active.can_start_sick_mode
