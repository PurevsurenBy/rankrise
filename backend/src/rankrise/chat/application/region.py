"""The first step of onboarding. A player's day depends on it, so nothing comes before it."""

from rankrise.chat.application.navigation import SETTINGS, back
from rankrise.chat.domain import voice
from rankrise.chat.domain.reply import Button, Reply, Rows, in_pairs
from rankrise.chat.domain.timezones import REGIONS

REGION = "tz:region:"


def region_buttons() -> Rows:
    return in_pairs([Button(region, REGION + region) for region in REGIONS])


def ask_region(current_timezone: str | None = None) -> Reply:
    """Without a timezone there is nowhere to go back to: the player has to choose."""
    way_back: Rows = () if current_timezone is None else ((back(SETTINGS),),)
    return Reply(voice.choose_region(current_timezone), (*region_buttons(), *way_back))
