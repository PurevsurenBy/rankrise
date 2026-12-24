"""Cities offered in the timezone menu. Players pick one whose clock matches theirs.

One city per clock rule in each region: Berlin also stands for Paris and Rome. Cities
that show the same time today are both listed only if their clocks change differently.
"""

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo


@dataclass(frozen=True, slots=True)
class City:
    name: str
    timezone: str

    def local_time(self, now: datetime) -> datetime:
        return now.astimezone(ZoneInfo(self.timezone))


REGIONS: dict[str, tuple[City, ...]] = {
    "Europe": (
        City("Azores", "Atlantic/Azores"),
        City("Reykjavik", "Atlantic/Reykjavik"),
        City("London", "Europe/London"),
        City("Berlin", "Europe/Berlin"),
        City("Athens", "Europe/Athens"),
        City("Istanbul", "Europe/Istanbul"),
    ),
    "Middle East": (
        City("Beirut", "Asia/Beirut"),
        City("Jerusalem", "Asia/Jerusalem"),
        City("Riyadh", "Asia/Riyadh"),
        City("Tehran", "Asia/Tehran"),
        City("Dubai", "Asia/Dubai"),
    ),
    "Asia": (
        City("Tbilisi", "Asia/Tbilisi"),
        City("Kabul", "Asia/Kabul"),
        City("Karachi", "Asia/Karachi"),
        City("Delhi", "Asia/Kolkata"),
        City("Kathmandu", "Asia/Kathmandu"),
        City("Dhaka", "Asia/Dhaka"),
        City("Yangon", "Asia/Yangon"),
        City("Bangkok", "Asia/Bangkok"),
        City("Ulaanbaatar", "Asia/Ulaanbaatar"),
        City("Tokyo", "Asia/Tokyo"),
        City("Vladivostok", "Asia/Vladivostok"),
        City("Magadan", "Asia/Magadan"),
        City("Kamchatka", "Asia/Kamchatka"),
    ),
    "Americas": (
        City("Honolulu", "Pacific/Honolulu"),
        City("Anchorage", "America/Anchorage"),
        City("Los Angeles", "America/Los_Angeles"),
        City("Vancouver", "America/Vancouver"),
        City("Edmonton", "America/Edmonton"),
        City("Winnipeg", "America/Winnipeg"),
        City("Phoenix", "America/Phoenix"),
        City("Denver", "America/Denver"),
        City("Mexico City", "America/Mexico_City"),
        City("Chicago", "America/Chicago"),
        City("Bogota", "America/Bogota"),
        City("New York", "America/New_York"),
        City("Havana", "America/Havana"),
        City("Caracas", "America/Caracas"),
        City("Halifax", "America/Halifax"),
        City("Santiago", "America/Santiago"),
        City("St. John's", "America/St_Johns"),
        City("Sao Paulo", "America/Sao_Paulo"),
        City("Nuuk", "America/Nuuk"),
    ),
    "Africa": (
        City("Praia", "Atlantic/Cape_Verde"),
        City("Accra", "Africa/Accra"),
        City("Casablanca", "Africa/Casablanca"),
        City("Lagos", "Africa/Lagos"),
        City("Cairo", "Africa/Cairo"),
        City("Johannesburg", "Africa/Johannesburg"),
        City("Nairobi", "Africa/Nairobi"),
    ),
    "Oceania": (
        City("Perth", "Australia/Perth"),
        City("Darwin", "Australia/Darwin"),
        City("Adelaide", "Australia/Adelaide"),
        City("Brisbane", "Australia/Brisbane"),
        City("Sydney", "Australia/Sydney"),
        City("Noumea", "Pacific/Noumea"),
        City("Auckland", "Pacific/Auckland"),
        City("Suva", "Pacific/Fiji"),
        City("Apia", "Pacific/Apia"),
        City("Pago Pago", "Pacific/Pago_Pago"),
        City("Kiritimati", "Pacific/Kiritimati"),
    ),
}


def cities_by_time(region: str, now: datetime) -> list[City]:
    """The region's cities from the earliest local time to the latest."""
    return sorted(
        REGIONS[region],
        key=lambda city: (city.local_time(now).utcoffset(), city.name),
    )


def find_city(timezone: str) -> City | None:
    return next(
        (city for cities in REGIONS.values() for city in cities if city.timezone == timezone), None
    )
