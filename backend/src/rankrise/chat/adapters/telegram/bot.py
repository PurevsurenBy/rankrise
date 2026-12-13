import structlog
from aiogram import Bot, Dispatcher

from rankrise.chat.adapters.telegram.handlers import start
from rankrise.chat.domain.voice import BuildInfo

log = structlog.get_logger(__name__)


def build_dispatcher(admin_id: int, build: BuildInfo) -> Dispatcher:
    """Dispatcher with every handler wired."""
    dispatcher = Dispatcher()
    dispatcher.include_router(start.build_router(admin_id, build))
    return dispatcher


async def run_polling(token: str, dispatcher: Dispatcher) -> None:
    """Long polling until SIGINT or SIGTERM."""
    bot = Bot(token=token)
    try:
        me = await bot.get_me()
        log.info("telegram.polling", username=me.username)
        await dispatcher.start_polling(bot, handle_signals=True)
    finally:
        await bot.session.close()
