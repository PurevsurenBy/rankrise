"""The System voice: short, structured, impersonal. Original wording."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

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
            "Send /delete at any time to erase your data.",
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


def deletion_warning(command: str, window: timedelta) -> str:
    minutes = int(window.total_seconds() // 60)
    return "\n".join(
        [
            HEADER,
            "Deletion requested. All your data will be erased. This cannot be undone.",
            "Backup copies expire within 12 months.",
            f'To proceed, send within {minutes} minutes: "{command}"',
        ]
    )


def deletion_done() -> str:
    return "\n".join([HEADER, "Player erased. Signal lost."])


def deletion_unavailable() -> str:
    return "\n".join(
        [
            HEADER,
            "Deletion is unavailable right now. Nothing was erased.",
            "Contact the person who invited you.",
        ]
    )
