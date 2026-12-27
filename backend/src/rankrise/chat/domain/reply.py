from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Button:
    """A tappable option. `action` comes back to the bot when it is pressed."""

    label: str
    action: str


type Rows = tuple[tuple[Button, ...], ...]

MAX_ROWS = 4  # below one message, so that it stays readable on a phone
MAX_PER_ROW = 3


@dataclass(frozen=True, slots=True)
class Reply:
    """A message for any platform, with optional rows of buttons below it.

    The text is HTML with only <b>, <i> and <blockquote>. Telegram takes it as it is; an
    adapter for a platform without HTML translates those tags.
    """

    text: str
    rows: Rows = ()


def in_rows(buttons: Sequence[Button], size: int) -> Rows:
    return tuple(tuple(buttons[i : i + size]) for i in range(0, len(buttons), size))


def in_pairs(buttons: Sequence[Button]) -> Rows:
    return in_rows(buttons, 2)


def shortened[T](values: Sequence[T]) -> Sequence[T]:
    """Every value, or every second, third... and the last, if they would need too many rows."""
    most = (MAX_ROWS - 1) * MAX_PER_ROW
    step = 1
    while len(kept := [*values[:-1:step], *values[-1:]]) > most:
        step += 1
    return kept


def in_pages(rows: Rows) -> tuple[Rows, ...]:
    """Split a long menu. Every page leaves room for a last row to move around with."""
    size = MAX_ROWS - 1
    return tuple(rows[i : i + size] for i in range(0, len(rows), size))
