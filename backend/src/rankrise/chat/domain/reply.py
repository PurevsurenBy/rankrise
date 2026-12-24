from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Button:
    """A tappable option. `action` comes back to the bot when it is pressed."""

    label: str
    action: str


@dataclass(frozen=True, slots=True)
class Reply:
    """A message for any platform, with optional rows of buttons below it."""

    text: str
    rows: tuple[tuple[Button, ...], ...] = ()
