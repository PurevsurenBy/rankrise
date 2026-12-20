from dataclasses import dataclass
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


@dataclass(frozen=True, slots=True)
class AccessPolicy:
    """Who may register. Only admins for now; invite codes come later."""

    admins: frozenset[PlatformAccount]

    def may_register(self, account: PlatformAccount) -> bool:
        return account in self.admins
