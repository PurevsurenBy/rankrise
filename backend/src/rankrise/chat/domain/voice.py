"""The System voice: short, structured, impersonal. Original wording.

Texts are HTML with only <b>, <i> and <blockquote>. Escape every value put into one: a
single "<" in a player's name would make Telegram refuse the whole message.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from html import escape

# Telegram has no coloured text or quotes, so a coloured mark sets a Penalty Quest apart.
DUE = "🟥"
CLEARED = "🟩"
BAR_LENGTH = 10  # fits on one line of a narrow phone


def _header(title: str, mark: str = "▣") -> str:
    return f"<b>{mark} RANKRISE // {title}</b>"


def _bold(value: object) -> str:
    return f"<b>{escape(str(value), quote=False)}</b>"


def _quote(lines: Iterable[str]) -> str:
    return f"<blockquote>{'\n'.join(lines)}</blockquote>"


HEADER = _header("SYSTEM")
DAILY_QUEST = _header("DAILY QUEST")
PENALTY_QUEST = _header("PENALTY QUEST", DUE)
CHOOSE_REGION = "Your day runs on your local time. Select your region."
STATE_EQUIPMENT = "Some tasks need equipment. Mark what you have at home."
EQUIPMENT_SAVED = "Equipment saved."
ASK_STRENGTH = "How many push-ups can you do in a row?"
ASK_ENDURANCE = "How long can you run without a break?"
FITNESS_SAVED = "Fitness saved. Your new targets start on Monday."
STATE_LIMITS = "The System assigns your Daily Quest. Mark what you cannot do."
DAY_OVER = "That day is over. Nothing changed."
QUEST_CHANGED = "That quest is over. Nothing recorded. This is the current one."


@dataclass(frozen=True, slots=True)
class BuildInfo:
    version: str

    def line(self) -> str:
        return f"<i>build {self.version}</i>"


def welcome_new(name: str, build: BuildInfo, next_step: str) -> str:
    return "\n".join(
        [
            HEADER,
            f"Signal acquired. Player registered: {_bold(name)}.",
            next_step,
            "You can erase your data at any time in Settings.",
            build.line(),
        ]
    )


def welcome_back(name: str, build: BuildInfo, next_step: str) -> str:
    return "\n".join(
        [
            HEADER,
            f"Signal reacquired. Welcome back, {_bold(name)}.",
            next_step,
            build.line(),
        ]
    )


def main_menu(
    name: str,
    *,
    complete: int,
    tasks: int,
    rank: str,
    level: str,
    streak: int,
    paused: bool,
    build: BuildInfo,
    penalty: Sequence[str] = (),
) -> str:
    """`level` and `penalty` are finished lines from this module."""
    progress = f"Daily Quest: {_bold(f'{complete} of {tasks}')} complete"
    return "\n".join(
        [
            HEADER,
            f"Signal stable. Player: {_bold(name)} · Rank {_bold(rank)}.",
            _quote(
                [
                    progress,
                    *penalty,
                    level,
                    streak_line(streak, paused=paused),
                ]
            ),
            build.line(),
        ]
    )


def settings(
    timezone: str,
    local_time: datetime,
    equipment: Sequence[str],
    fitness: str | None,
    excluded: Sequence[str],
    notice: str | None = None,
) -> str:
    """`notice` is a finished line from this module."""
    return "\n".join(
        [
            _header("SETTINGS"),
            *([notice] if notice else []),
            _quote(
                [
                    f"Timezone: {_bold(timezone)}",
                    f"Local time: {_bold(f'{local_time:%H:%M}')}",
                    f"Equipment: {_bold(', '.join(equipment) or 'none')}",
                    f"Fitness: {_bold(fitness or 'not set')}",
                    f"Cannot do: {_bold(', '.join(excluded) or 'nothing marked')}",
                ]
            ),
            "<i>New equipment and fitness count from Monday. "
            "Other changes take effect at once.</i>",
        ]
    )


def invite_offer(lifetime: timedelta, group_players: int, group_lifetime: timedelta) -> str:
    return "\n".join(
        [
            _header("INVITE"),
            f"A personal link registers {_bold('one player')} "
            f"and expires after {lifetime.days} days.",
            f"A group link registers the {_bold(f'first {group_players} players')} "
            f"and expires after {group_lifetime.days} days.",
            "<i>A new group link closes the one before.</i>",
        ]
    )


def invite_issued(link: str, expires_at: datetime, max_players: int) -> str:
    valid_for = "one player" if max_players == 1 else f"the first {max_players} players"
    return "\n".join(
        [
            _header("INVITE"),
            f"Invite issued. Valid for {valid_for}.",
            f"Expires {_bold(f'{expires_at.astimezone(UTC):%Y-%m-%d %H:%M} UTC')}.",
            escape(link),
            "<i>Copy the link before you go back. It is shown only once.</i>",
        ]
    )


def invite_rejected() -> str:
    return "\n".join(
        [
            HEADER,
            "Invite not accepted: unknown, expired or already used up.",
            "Request a new one from the person who invited you.",
        ]
    )


def deletion_warning(window: timedelta, *, expired: bool = False) -> str:
    """`expired` if the player confirmed too late and has to do it again."""
    minutes = int(window.total_seconds() // 60)
    return "\n".join(
        [
            _header("DELETE DATA"),
            *(["Confirmation expired. Nothing was erased."] if expired else []),
            "All your data will be erased. <b>This cannot be undone.</b>",
            "Backup copies expire after 90 days.",
            f"To proceed, confirm within {_bold(f'{minutes} minutes')}.",
        ]
    )


def deletion_done() -> str:
    return "\n".join([HEADER, "Player erased. Signal lost."])


def deletion_unavailable() -> str:
    return "\n".join(
        [
            _header("DELETE DATA"),
            "Deletion is unavailable right now. Nothing was erased.",
            "Contact the person who invited you.",
        ]
    )


def choose_region(current_timezone: str | None) -> str:
    lines = [_header("TIMEZONE"), CHOOSE_REGION]
    if current_timezone is not None:
        lines.insert(1, f"Current timezone: {_bold(current_timezone)}.")
    return "\n".join(lines)


def choose_city(region: str) -> str:
    return "\n".join(
        [_header("TIMEZONE"), f"{_bold(region)}. Select the city whose clock matches yours."]
    )


def timezone_set(city: str) -> str:
    return f"Timezone set: {_bold(city)}."


def next_after_timezone(city: str, local_time: datetime, next_step: str) -> str:
    """The next step of onboarding, right after the first."""
    confirmation = f"{timezone_set(city)} Local time {_bold(f'{local_time:%H:%M}')}."
    return "\n".join([HEADER, confirmation, next_step])


def state_equipment(owned: Sequence[str]) -> str:
    """Names what is marked, because some may be on another page."""
    lines = [_header("EQUIPMENT"), STATE_EQUIPMENT]
    if owned:
        lines.append(_quote([escape(", ".join(owned))]))
    else:
        lines.append("<i>Nothing at home? Confirm without a mark.</i>")
    return "\n".join(lines)


def fitness_question(number: int, question: str) -> str:
    return "\n".join(
        [
            _header("FITNESS"),
            f"Question {number} of 2. {_bold(question)}",
            "<i>This sets your exercise targets. An estimate is enough.</i>",
        ]
    )


def state_limits(excluded: Sequence[str], allowed: int, *, full: bool = False) -> str:
    """Names the marked tasks, because some may be on another page."""
    lines = [
        _header("LIMITS"),
        STATE_LIMITS,
        f"Marked: {_bold(len(excluded))} of up to {allowed}.",
    ]
    if excluded:
        lines.append(_quote([escape(", ".join(excluded))]))
    if full:
        lines.append("Limit reached. Remove a mark to add another.")
    return "\n".join(lines)


def progress_bar(done: int, whole: int) -> str:
    """Rounded down, so that it looks full only when it is."""
    filled = BAR_LENGTH * done // whole
    return f"{'▰' * filled}{'▱' * (BAR_LENGTH - filled)} {100 * done // whole}%"


def level_line(level: int, xp: int, xp_to_next: int, xp_today: int | None = None) -> str:
    """The level, with a bar below it that fills up towards the next one."""
    line = f"Level {_bold(level)} · {xp} of {xp_to_next} XP"
    if xp_today is not None:
        line += f" · {xp_today} today"
    return f"{line}\n{progress_bar(xp, xp_to_next)}"


def level_reached(level: int) -> str:
    return _bold(f"Level {level} reached.")


def rank_reached(rank: str, bonus: int) -> str:
    reached = _bold(f"Rank {rank} reached.")
    return f"{reached} From tomorrow: {_bold(f'{bonus}%')} more XP and higher targets."


def rank_lines(rank: str, bonus: int, following: tuple[str, int] | None) -> list[str]:
    """The rank with its XP bonus, and the next rank with the level that brings it."""
    line = f"Rank {_bold(rank)}"
    lines = [f"{line} · {bonus}% more XP" if bonus else line]
    if following is not None:
        lines.append(f"Next: rank {_bold(following[0])} at level {following[1]}")
    return lines


def streak_line(days: int, *, paused: bool) -> str:
    line = f"Streak: {_bold(f'{days} {"day" if days == 1 else "days"}')}"
    return f"{line} · paused" if paused else line


def daily_quest(
    tasks: Sequence[tuple[str, bool]],
    *,
    physical: bool,
    level: str,
    streak: int,
    paused: bool,
    penalty: Sequence[str] = (),
    notices: Sequence[str] = (),
) -> str:
    """The quest with each task's progress and whether it is complete.

    `level`, `penalty` and `notices` are finished lines from this module.
    """
    complete = sum(done for _, done in tasks)
    if complete == len(tasks):
        status = "Daily Quest cleared."
    elif complete:
        status = f"{_bold(f'{complete} of {len(tasks)}')} complete."
    else:
        status = "Daily Quest assigned."
    checklist = (f"{'✓' if done else '▢'} {escape(summary)}" for summary, done in tasks)
    lines = [DAILY_QUEST, *notices, status, _quote(checklist), *penalty, level]
    if streak or paused:
        lines.append(streak_line(streak, paused=paused))
    hints = ["New tasks every Monday. Cannot do one? Open Settings, then Limits."]
    if complete < len(tasks):
        lines.append("Select a task to record progress.")
        if physical:
            hints.insert(0, "Stop any exercise that hurts.")
    lines.append(f"<i>{'\n'.join(hints)}</i>")
    return "\n".join(lines)


def add_progress(summary: str, *, complete: bool, notices: Sequence[str] = ()) -> str:
    next_step = "Task complete." if complete else "Select how much to add."
    return "\n".join([DAILY_QUEST, *notices, _bold(summary), next_step])


def fix_total(summary: str, *, title: str = DAILY_QUEST) -> str:
    return "\n".join([title, _bold(summary), "Select the correct total for today."])


def penalty_line(summary: str, *, complete: bool) -> str:
    if complete:
        return f"{CLEARED} Penalty Quest cleared."
    return f"{DUE} Penalty Quest: {_bold(summary)}, due today"


def penalty_block(summary: str, *, complete: bool) -> str:
    """The Penalty Quest below the Daily Quest, in a block of its own."""
    mark, box, state = (CLEARED, "✓", "Cleared.") if complete else (DUE, "▢", "Due today.")
    title = _bold(f"{mark} PENALTY QUEST")
    return "\n".join([title, _quote([f"{box} {escape(summary)}", state])])


def penalty_failed(xp: int, level: int | None = None, rank: str | None = None) -> str:
    """With the level and the rank the player fell to, if they did."""
    line = f"Penalty Quest failed yesterday. {_bold(f'{xp} XP')} removed."
    if level is None:
        return line
    fell_to = f"level {level}" if rank is None else f"level {level} and rank {rank}"
    return f"{line} You fell to {_bold(fell_to)}."


def penalty_quest(
    summary: str,
    *,
    complete: bool,
    physical: bool,
    clear_xp: int,
    fail_xp: int,
    notices: Sequence[str] = (),
) -> str:
    """`notices` are finished lines from this module."""
    if complete:
        return "\n".join(
            [
                _header("PENALTY QUEST", CLEARED),
                *notices,
                _bold(summary),
                f"Penalty lifted. {_bold(f'{clear_xp} XP')} earned.",
            ]
        )
    hints = [f"This comes on top of today's quest. Clearing it earns {clear_xp} XP."]
    if physical:
        hints.append("Stop any exercise that hurts.")
    return "\n".join(
        [
            PENALTY_QUEST,
            *notices,
            "Yesterday's quest was not cleared.",
            _quote([_bold(summary)]),
            f"Clear it by midnight, or lose {_bold(f'{fail_xp} XP')}.",
            "That can cost you your level and rank.",
            f"<i>{'\n'.join(hints)}</i>",
        ]
    )


def no_penalty() -> str:
    return "\n".join([_header("PENALTY QUEST"), "No Penalty Quest is due today."])


def status(
    name: str,
    rank: Sequence[str],
    level: str,
    total_xp: int,
    stats: Sequence[tuple[str, int]],
    *,
    streak: int,
    paused: bool,
) -> str:
    """`rank` and `level` are finished lines from this module."""
    return "\n".join(
        [
            _header("STATUS"),
            f"Player: {_bold(name)}",
            _quote(
                [
                    *rank,
                    level,
                    f"Total: {_bold(f'{total_xp} XP')}",
                    streak_line(streak, paused=paused),
                ]
            ),
            "<b>Stats</b>",
            _quote(f"{escape(stat)}: {_bold(points)}" for stat, points in stats),
        ]
    )


def rest(
    *,
    shield: bool,
    sick_until: date | None,
    cleared: bool,
    shields_left: int,
    shields: int,
    sick_days_left: int,
    notice: str | None = None,
) -> str:
    """What covers today and what is left. `notice` is a finished line from this module."""
    if sick_until is not None:
        today = f"sick mode, until {sick_until.day} {sick_until:%B}"
    elif shield:
        today = "rest shield"
    else:
        today = "quest cleared" if cleared else "not covered"
    lines = [
        f"Today: {_bold(today)}",
        f"Rest shields: {_bold(f'{shields_left} of {shields}')} left this week",
    ]
    if sick_until is None:
        available = f"up to {sick_days_left} {'day' if sick_days_left == 1 else 'days'}"
        lines.append(
            f"Sick mode: {_bold(available if sick_days_left else 'after your next full clear')}"
        )
    return "\n".join(
        [
            _header("REST"),
            *([notice] if notice else []),
            _quote(lines),
            "A covered day does not break your streak and brings no Penalty Quest.",
            "Covering today also lifts a Penalty Quest due today.",
            "<i>Shields return every Monday. You can still clear a covered day.</i>",
        ]
    )
