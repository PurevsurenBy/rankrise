from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Provider(StrEnum):
    TELEGRAM = "telegram"
    DISCORD = "discord"


@dataclass(frozen=True, slots=True)
class PlatformAccount:
    """One account on one chat platform, e.g. a Telegram user ID."""

    provider: Provider
    external_id: str


@dataclass(frozen=True, slots=True)
class Player:
    user_id: int
    display_name: str
    timezone: str
    timezone_confirmed: bool = False  # False while it is still the default


@dataclass(frozen=True, slots=True)
class Invite:
    """A code that lets new players register, until it is used up or expires."""

    code: str
    expires_at: datetime
    max_players: int = 1


@dataclass(frozen=True, slots=True)
class AccessPolicy:
    """Admins register without an invite and may issue invites to others."""

    admins: frozenset[PlatformAccount]

    def is_admin(self, account: PlatformAccount) -> bool:
        return account in self.admins
