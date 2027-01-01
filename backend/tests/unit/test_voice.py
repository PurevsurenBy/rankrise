from datetime import UTC, date, datetime

import pytest

from rankrise.chat.domain import voice

BUILD = voice.BuildInfo(version="0.1.0")


def test_welcome_new() -> None:
    assert voice.welcome_new("Purev", BUILD, voice.CHOOSE_REGION) == (
        "<b>▣ RANKRISE // SYSTEM</b>\n"
        "Signal acquired. Player registered: <b>Purev</b>.\n"
        "Your day runs on your local time. Select your region.\n"
        "You can erase your data at any time in Settings.\n"
        "<i>build 0.1.0</i>"
    )


def test_main_menu() -> None:
    level = voice.level_line(4, 140, 260)
    text = voice.main_menu(
        "Purev", complete=1, tasks=4, rank="D", level=level, streak=3, paused=False, build=BUILD
    )
    assert text == (
        "<b>▣ RANKRISE // SYSTEM</b>\n"
        "Signal stable. Player: <b>Purev</b> · Rank <b>D</b>.\n"
        "<blockquote>Daily Quest: <b>1 of 4</b> complete\n"
        "Level <b>4</b> · 140 of 260 XP\n"
        "▰▰▰▰▰▱▱▱▱▱ 53%\n"
        "Streak: <b>3 days</b></blockquote>\n"
        "<i>build 0.1.0</i>"
    )


def test_settings() -> None:
    local_time = datetime(2026, 12, 25, 20, 5, tzinfo=UTC)
    assert voice.settings(
        "Asia/Ulaanbaatar", local_time, ["Bike"], None, ["Push-ups", "Squats"]
    ) == (
        "<b>▣ RANKRISE // SETTINGS</b>\n"
        "<blockquote>Timezone: <b>Asia/Ulaanbaatar</b>\n"
        "Local time: <b>20:05</b>\n"
        "Equipment: <b>Bike</b>\n"
        "Fitness: <b>not set</b>\n"
        "Cannot do: <b>Push-ups, Squats</b></blockquote>\n"
        "<i>New equipment and fitness count from Monday. Other changes take effect at once.</i>"
    )


def test_daily_quest() -> None:
    text = voice.daily_quest(
        [("Walk · 20 min", True), ("Reading · 5 of 15 min", False)],
        physical=True,
        level=voice.level_line(4, 140, 260, 40),
        streak=3,
        paused=False,
    )
    assert text == (
        "<b>▣ RANKRISE // DAILY QUEST</b>\n"
        "<b>1 of 2</b> complete.\n"
        "<blockquote>✓ Walk · 20 min\n"
        "▢ Reading · 5 of 15 min</blockquote>\n"
        "Level <b>4</b> · 140 of 260 XP · 40 today\n"
        "▰▰▰▰▰▱▱▱▱▱ 53%\n"
        "Streak: <b>3 days</b>\n"
        "Select a task to record progress.\n"
        "<i>Stop any exercise that hurts.\n"
        "New tasks every Monday. Cannot do one? Open Settings, then Limits.</i>"
    )


def test_status() -> None:
    stats = [("Strength", 0), ("Vitality", 4)]
    rank = voice.rank_lines("D", 25, ("C", 15))
    assert voice.status(
        "Purev", rank, voice.level_line(4, 140, 260), 490, stats, streak=3, paused=False
    ) == (
        "<b>▣ RANKRISE // STATUS</b>\n"
        "Player: <b>Purev</b>\n"
        "<blockquote>Rank <b>D</b> · 25% more XP\n"
        "Next: rank <b>C</b> at level 15\n"
        "Level <b>4</b> · 140 of 260 XP\n"
        "▰▰▰▰▰▱▱▱▱▱ 53%\n"
        "Total: <b>490 XP</b>\n"
        "Streak: <b>3 days</b></blockquote>\n"
        "<b>Stats</b>\n"
        "<blockquote>Strength: <b>0</b>\n"
        "Vitality: <b>4</b></blockquote>"
    )


def test_the_lowest_and_the_highest_rank() -> None:
    lowest = ["Rank <b>E</b>", "Next: rank <b>D</b> at level 6"]
    assert voice.rank_lines("E", 0, ("D", 6)) == lowest
    assert voice.rank_lines("S", 125, None) == ["Rank <b>S</b> · 125% more XP"]


def test_a_failed_penalty_names_what_it_cost() -> None:
    failed = "Penalty Quest failed yesterday. <b>150 XP</b> removed."
    assert voice.penalty_failed(150) == failed
    assert voice.penalty_failed(150, 4) == f"{failed} You fell to <b>level 4</b>."
    both = f"{failed} You fell to <b>level 5 and rank E</b>."
    assert voice.penalty_failed(150, 5, "E") == both


@pytest.mark.parametrize(
    ("done", "bar"),
    [(0, "▱▱▱▱▱▱▱▱▱▱ 0%"), (25, "▰▰▰▰▰▱▱▱▱▱ 50%"), (49, "▰▰▰▰▰▰▰▰▰▱ 98%"), (50, "▰▰▰▰▰▰▰▰▰▰ 100%")],
)
def test_a_progress_bar_is_full_only_at_the_end(done: int, bar: str) -> None:
    assert voice.progress_bar(done, 50) == bar


def test_values_are_escaped() -> None:
    assert "<b>&lt;3 &amp; co</b>" in voice.welcome_back("<3 & co", BUILD, voice.STATE_LIMITS)


def test_every_message_has_header_and_build_and_no_exclamation_marks() -> None:
    for text in (
        voice.welcome_new("Purev", BUILD, voice.CHOOSE_REGION),
        voice.welcome_back("Purev", BUILD, voice.STATE_LIMITS),
    ):
        assert text.startswith(voice.HEADER)
        assert text.endswith("<i>build 0.1.0</i>")
        assert "!" not in text


def test_rest() -> None:
    text = voice.rest(
        shield=False,
        sick_until=None,
        cleared=False,
        shields_left=1,
        shields=2,
        sick_days_left=0,
    )
    assert text == (
        "<b>▣ RANKRISE // REST</b>\n"
        "<blockquote>Today: <b>not covered</b>\n"
        "Rest shields: <b>1 of 2</b> left this week\n"
        "Sick mode: <b>after your next full clear</b></blockquote>\n"
        "A covered day does not break your streak and brings no Penalty Quest.\n"
        "Covering today also lifts a Penalty Quest due today.\n"
        "<i>Shields return every Monday. You can still clear a covered day.</i>"
    )
    sick = voice.rest(
        shield=False,
        sick_until=date(2027, 1, 1),
        cleared=False,
        shields_left=2,
        shields=2,
        sick_days_left=7,
    )
    assert "Today: <b>sick mode, until 1 January</b>" in sick
    assert "Sick mode:" not in sick


def test_a_penalty_has_a_block_of_its_own() -> None:
    penalty = voice.penalty_block("Push-ups · 20", complete=False)
    text = voice.daily_quest(
        [("Walk · 10 min", True), ("Squats · 30", True)],
        physical=True,
        level=voice.level_line(1, 10, 50, 10),
        streak=0,
        paused=False,
        penalty=[penalty],
    )
    assert text.startswith(
        "<b>▣ RANKRISE // DAILY QUEST</b>\n"
        "Daily Quest cleared.\n"
        "<blockquote>✓ Walk · 10 min\n✓ Squats · 30</blockquote>\n"
        "<b>🟥 PENALTY QUEST</b>\n"
        "<blockquote>▢ Push-ups · 20\nDue today.</blockquote>\n"
        "Level <b>1</b> · 10 of 50 XP · 10 today\n"
        "▰▰▱▱▱▱▱▱▱▱ 20%\n"
    )
