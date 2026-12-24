from datetime import UTC, datetime

import pytest

from rankrise.chat.application.timezone import SET
from rankrise.chat.domain.timezones import REGIONS, cities_by_time, find_city

CITIES = [city for cities in REGIONS.values() for city in cities]


def test_every_city_has_a_real_timezone_that_fits_in_a_button() -> None:
    for city in CITIES:
        assert city.local_time(datetime(2026, 7, 1, tzinfo=UTC)).tzinfo is not None
        assert len(f"{SET}{city.timezone}".encode()) <= 64  # Telegram's limit
        assert find_city(city.timezone) == city  # so no timezone is listed twice


@pytest.mark.parametrize("month", [1, 7])
def test_cities_run_from_earliest_to_latest_clock(month: int) -> None:
    now = datetime(2026, month, 1, 12, tzinfo=UTC)
    for region in REGIONS:
        times = [city.local_time(now).replace(tzinfo=None) for city in cities_by_time(region, now)]
        assert times == sorted(times)
