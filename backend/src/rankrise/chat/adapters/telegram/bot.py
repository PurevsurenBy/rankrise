import structlog
from aiogram import Bot, Dispatcher

from rankrise.chat.adapters.telegram.handlers import start
from rankrise.chat.application.start import StartCommand

log = structlog.get_logger(__name__)


def build_dispatcher(start_command: StartCommand) -> Dispatcher:
    """Dispatcher with every handler wired. Dependencies reach handlers as keyword arguments."""
    dispatcher = Dispatcher(start_command=start_command)
    dispatcher.include_router(start.build_router())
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
