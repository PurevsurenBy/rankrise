from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from aiogram.utils.deep_linking import create_start_link

from rankrise.chat.adapters.telegram import replies
from rankrise.chat.application.invite import INVITE_PREFIX, InviteMenu
from rankrise.identity.api import PlatformAccount, Provider


async def on_invite(message: Message, invite_menu: InviteMenu) -> None:
    if message.from_user is None:
        return
    account = PlatformAccount(Provider.TELEGRAM, str(message.from_user.id))
    await replies.send(message, invite_menu.open(account))


async def on_button(callback: CallbackQuery, bot: Bot, invite_menu: InviteMenu) -> None:
    account = PlatformAccount(Provider.TELEGRAM, str(callback.from_user.id))
    reply = await invite_menu.press(
        account, callback.data or "", lambda code: create_start_link(bot, code)
    )
    await replies.update(callback, reply)


def build_router() -> Router:
    """A fresh router per dispatcher; aiogram routers attach to only one parent."""
    router = Router(name="invite")
    # Private chats only, so a code is never posted to a group.
    router.message.register(on_invite, Command("invite"), F.chat.type == ChatType.PRIVATE)
    router.callback_query.register(on_button, F.data.startswith(INVITE_PREFIX))
    return router
