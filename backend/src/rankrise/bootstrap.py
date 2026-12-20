"""Composition root: the only module that wires adapters from several contexts together."""

from alembic import command
from alembic.config import Config
from pydantic import SecretStr

from rankrise.chat.api import BuildInfo, StartCommand, build_dispatcher, run_polling
from rankrise.identity.api import PlatformAccount, Provider, build_register_player
from rankrise.platform import db
from rankrise.platform.clock import SystemClock
from rankrise.platform.config import Settings

MIGRATIONS = "rankrise:migrations"


class ConfigurationError(Exception):
    """A setting the requested command needs is missing."""


def admin_accounts(settings: Settings) -> frozenset[PlatformAccount]:
    if settings.admin_telegram_user_id is None:
        return frozenset()
    return frozenset({PlatformAccount(Provider.TELEGRAM, str(settings.admin_telegram_user_id))})


def _bot_token(settings: Settings) -> SecretStr:
    token = settings.telegram_bot_token
    if token is None or settings.admin_telegram_user_id is None:
        missing = [
            name
            for name, value in (
                ("TELEGRAM_BOT_TOKEN", token),
                ("ADMIN_TELEGRAM_USER_ID", settings.admin_telegram_user_id),
            )
            if value is None
        ]
        raise ConfigurationError(f"`rankrise bot` needs {' and '.join(missing)}")
    return token


async def run_bot(settings: Settings) -> None:
    token = _bot_token(settings)
    engine = db.create_engine(settings.database_url)
    try:
        register = build_register_player(
            db.create_session_factory(engine),
            SystemClock(),
            settings.default_timezone,
            admin_accounts(settings),
        )
        build = BuildInfo(version=settings.app_version, commit=settings.git_commit)
        dispatcher = build_dispatcher(StartCommand(register, build))
        await run_polling(token.get_secret_value(), dispatcher)
    finally:
        await engine.dispose()


def migrations_config(database_url: str) -> Config:
    config = Config()
    config.set_main_option("script_location", MIGRATIONS)
    config.attributes["database_url"] = database_url
    return config


def run_migrations(settings: Settings) -> None:
    """Upgrade the database schema to the newest migration."""
    command.upgrade(migrations_config(settings.database_url), "head")


async def healthcheck(settings: Settings) -> None:
    """Raise if the database does not answer."""
    engine = db.create_engine(settings.database_url)
    try:
        await db.ping(engine)
    finally:
        await engine.dispose()
