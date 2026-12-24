from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.utils.deep_linking import create_start_link

from rankrise.chat.application.invite import InviteCommand
from rankrise.identity.api import PlatformAccount, Provider


async def on_invite(message: Message, bot: Bot, invite_command: InviteCommand) -> None:
    if message.from_user is None:
        return
    account = PlatformAccount(Provider.TELEGRAM, str(message.from_user.id))
    reply = await invite_command(account, lambda code: create_start_link(bot, code))
    if reply is not None:
        await message.answer(reply)


def build_router() -> Router:
    """A fresh router per dispatcher; aiogram routers attach to only one parent."""
    router = Router(name="invite")
    # Private chats only, so a code is never posted to a group.
    router.message.register(on_invite, Command("invite"), F.chat.type == ChatType.PRIVATE)
    return router
