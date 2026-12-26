from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Button:
    """A tappable option. `action` comes back to the bot when it is pressed."""

    label: str
    action: str


type Rows = tuple[tuple[Button, ...], ...]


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
