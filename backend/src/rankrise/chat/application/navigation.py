"""Where buttons lead. Every screen has one parent, so "« Back" needs no memory of the way in.

Buttons in messages already sent keep working only while these values stay the same.
"""

from rankrise.chat.domain.reply import Button

MAIN = "menu:main"
QUEST = "log:quest"
PENALTY = "penalty:open"
STATUS = "status:show"
REST = "rest:open"
SETTINGS = "menu:settings"
LIMITS = "limit:open"
EQUIPMENT_MENU = "gear:open"
FITNESS = "fit:open"
TIMEZONE = "tz:regions"
INVITE = "invite:open"
ISSUE_INVITE = "invite:issue"
ISSUE_GROUP_INVITE = "invite:group"
DELETE = "delete:open"
ERASE = "delete:erase"


def back(parent: str) -> Button:
    return Button("« Back", parent)
