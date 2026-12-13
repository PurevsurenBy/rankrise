"""Composition root: builds each process from settings and the contexts' public APIs."""

from rankrise.chat.api import BuildInfo, build_dispatcher, run_polling
from rankrise.platform.config import Settings


async def run_bot(settings: Settings) -> None:
    build = BuildInfo(version=settings.app_version, commit=settings.git_commit)
    dispatcher = build_dispatcher(settings.admin_telegram_user_id, build)
    await run_polling(settings.telegram_bot_token.get_secret_value(), dispatcher)
