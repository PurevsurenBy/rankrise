"""The System voice: short, structured, impersonal. Original wording."""

from dataclasses import dataclass
from datetime import UTC, datetime

HEADER = "▣ RANKRISE // SYSTEM"


@dataclass(frozen=True, slots=True)
class BuildInfo:
    version: str
    commit: str

    def line(self) -> str:
        return f"build {self.version} ({self.commit[:7]})"


def welcome_new(name: str, build: BuildInfo) -> str:
    return "\n".join(
        [
            HEADER,
            f"Signal acquired. Player registered: {name}.",
            "Further instructions will follow.",
            build.line(),
        ]
    )


def welcome_back(name: str, build: BuildInfo) -> str:
    return "\n".join(
        [
            HEADER,
            f"Signal reacquired. Welcome back, {name}.",
            "Further instructions will follow.",
            build.line(),
        ]
    )


def invite_issued(link: str, expires_at: datetime) -> str:
    return "\n".join(
        [
            HEADER,
            "Invite issued. Valid for one player.",
            f"Expires {expires_at.astimezone(UTC):%Y-%m-%d %H:%M} UTC.",
            link,
        ]
    )


def invite_rejected() -> str:
    return "\n".join(
        [
            HEADER,
            "Invite not accepted: unknown, already used or expired.",
            "Request a new one from the person who invited you.",
        ]
    )
