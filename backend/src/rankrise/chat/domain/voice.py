"""The System voice: short, structured, impersonal. Original wording."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

HEADER = "▣ RANKRISE // SYSTEM"
CHOOSE_REGION = "Your day runs on your local time. Select your region."
STATE_LIMITS = "The System assigns your Daily Quest. Mark what you cannot do."
ONBOARDED = "Send /quest for your Daily Quest and /status for your level."
QUEST_CHANGED = "That quest is over. Nothing recorded. This is the current one."


@dataclass(frozen=True, slots=True)
class BuildInfo:
    version: str
    commit: str

    def line(self) -> str:
        return f"build {self.version} ({self.commit[:7]})"


def welcome_new(name: str, build: BuildInfo, next_step: str) -> str:
    return "\n".join(
        [
            HEADER,
            f"Signal acquired. Player registered: {name}.",
            next_step,
            "Send /delete at any time to erase your data.",
            build.line(),
        ]
    )


def welcome_back(name: str, build: BuildInfo, next_step: str) -> str:
    return "\n".join(
        [
            HEADER,
            f"Signal reacquired. Welcome back, {name}.",
            next_step,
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
            "Backup copies expire after 90 days.",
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


def choose_region(current_timezone: str | None) -> str:
    lines = [HEADER, CHOOSE_REGION]
    if current_timezone is not None:
        lines.insert(1, f"Current timezone: {current_timezone}.")
    return "\n".join(lines)


def choose_city(region: str) -> str:
    return "\n".join([HEADER, f"{region}. Select the city whose clock matches yours."])


def timezone_set(
    city: str, local_time: datetime, next_step: str = "Send /timezone to change it."
) -> str:
    return "\n".join(
        [
            HEADER,
            f"Timezone set: {city}. Local time {local_time:%H:%M}.",
            next_step,
        ]
    )


def state_limits(excluded: int, allowed: int) -> str:
    return "\n".join([HEADER, STATE_LIMITS, f"Marked: {excluded} of up to {allowed}."])


def level_line(level: int, xp: int, xp_to_next: int) -> str:
    return f"Level {level} · {xp} of {xp_to_next} XP"


def level_reached(level: int) -> str:
    return f"Level {level} reached."


def streak_line(days: int) -> str:
    return f"Streak: {days} {'day' if days == 1 else 'days'}"


def daily_quest(
    tasks: Sequence[tuple[str, bool]],
    *,
    physical: bool,
    level: str,
    xp_today: int,
    streak: int,
    notices: Sequence[str] = (),
) -> str:
    """The quest with each task's progress and whether it is complete."""
    complete = sum(done for _, done in tasks)
    if complete == len(tasks):
        status = "Daily Quest cleared."
    elif complete:
        status = f"Daily Quest: {complete} of {len(tasks)} complete."
    else:
        status = "Daily Quest assigned."
    lines = [HEADER, *notices, status]
    lines += [*(f"{'✓' if done else '▢'} {summary}" for summary, done in tasks)]
    lines.append(f"{level} · {xp_today} today")
    if streak:
        lines.append(streak_line(streak))
    if complete < len(tasks):
        lines.append("Select a task to record progress.")
        if physical:
            lines.append("Stop any exercise that hurts.")
    lines.append("New tasks every Monday. Send /limits if you cannot do one.")
    return "\n".join(lines)


def add_progress(summary: str, *, complete: bool, notices: Sequence[str] = ()) -> str:
    next_step = "Task complete." if complete else "Select how much to add."
    return "\n".join([HEADER, *notices, summary, next_step])


def fix_total(summary: str) -> str:
    return "\n".join([HEADER, summary, "Select the correct total for today."])


def status(
    name: str, level: str, total_xp: int, streak: int, stats: Sequence[tuple[str, int]]
) -> str:
    return "\n".join(
        [
            HEADER,
            f"Player: {name}",
            level,
            f"Total: {total_xp} XP",
            streak_line(streak),
            *(f"{stat}: {points}" for stat, points in stats),
        ]
    )
