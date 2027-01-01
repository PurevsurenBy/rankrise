"""Composition root: the only module that wires adapters from several contexts together."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import structlog
from alembic import command
from alembic.config import Config
from procrastinate import App
from pydantic import SecretStr
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise.chat.api import (
    BuildInfo,
    Commands,
    DeleteMenu,
    EquipmentMenu,
    FitnessMenu,
    InviteMenu,
    MainMenu,
    PenaltyMenu,
    PenaltyReminder,
    QuestMenu,
    RestMenu,
    SettingsMenu,
    SqlSentReminders,
    SqlUpdateLog,
    StartCommand,
    StatusMenu,
    TimezoneMenu,
    build_cleanup_blueprint,
    build_dispatcher,
    build_reminder_blueprint,
    run_polling,
    telegram_sender,
)
from rankrise.game.api import build_rest, build_scores
from rankrise.identity.api import (
    PlatformAccount,
    Provider,
    build_create_invite,
    build_delete_player,
    build_player_settings,
    build_reapply_deletions,
    build_register_player,
    build_tombstone_cleanup_blueprint,
    forget_old_tombstones,
    load_accounts,
    load_players_with_timezone,
    load_tombstones,
)
from rankrise.platform import backup, db, dev_clock, heartbeat
from rankrise.platform.clock import Clock, FakeClock, SystemClock
from rankrise.platform.config import Settings
from rankrise.platform.jobs import create_job_app
from rankrise.quests.api import (
    build_assigned_tasks,
    build_end_of_day,
    build_end_of_day_blueprint,
    build_penalty_quests,
    build_quest_log,
)

log = structlog.get_logger(__name__)

MIGRATIONS = "rankrise:migrations"


class ConfigurationError(Exception):
    """A setting the requested command needs is missing or not allowed."""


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


async def build_clock(settings: Settings, engine: AsyncEngine) -> Clock:
    """System time, except in dev: real time plus the offset `dev advance-day` stored."""
    if settings.is_dev:
        return FakeClock(offset=await dev_clock.load_offset(engine))
    return SystemClock()


async def run_bot(settings: Settings) -> None:
    token = _bot_token(settings)
    engine = db.create_engine(settings.database_url)
    try:
        clock = await build_clock(settings, engine)
        session_factory = db.create_session_factory(engine)
        admins = admin_accounts(settings)
        register = build_register_player(session_factory, clock, settings.default_timezone, admins)
        create_invite = build_create_invite(session_factory, clock, admins)
        salt = settings.deletion_hash_salt
        if salt is None:
            log.warning("deletion.unavailable", reason="DELETION_HASH_SALT is not set")
        delete_player = build_delete_player(
            session_factory, clock, salt.get_secret_value() if salt is not None else None
        )
        before_update = None
        if isinstance(clock, FakeClock):
            fake = clock

            async def refresh_dev_clock() -> None:
                """Pick up `dev advance-day` without restarting the bot."""
                fake.offset = await dev_clock.load_offset(engine)

            before_update = refresh_dev_clock
        build = BuildInfo(version=settings.app_version)
        player_settings = build_player_settings(session_factory)
        scores = build_scores(session_factory)
        tasks = build_assigned_tasks(session_factory, scores)
        quest_log = build_quest_log(session_factory, scores)
        penalties = build_penalty_quests(session_factory, scores)
        quest = QuestMenu(player_settings, tasks, quest_log, scores, penalties, clock)
        main_menu = MainMenu(player_settings, tasks, quest_log, scores, penalties, build, clock)
        settings_menu = SettingsMenu(player_settings, tasks, create_invite.allowed, clock)
        commands = Commands(
            start=StartCommand(register, tasks, main_menu, build),
            main=main_menu,
            settings=settings_menu,
            invite=InviteMenu(create_invite),
            delete=DeleteMenu(delete_player),
            timezone=TimezoneMenu(player_settings, tasks, settings_menu, clock),
            equipment=EquipmentMenu(player_settings, tasks, settings_menu),
            fitness=FitnessMenu(player_settings, tasks, settings_menu),
            quest=quest,
            penalty=PenaltyMenu(player_settings, penalties, scores, clock),
            status=StatusMenu(player_settings, scores, clock),
            rest=RestMenu(player_settings, build_rest(session_factory), clock),
        )
        dispatcher = build_dispatcher(commands, SqlUpdateLog(session_factory, clock), before_update)
        await run_polling(token.get_secret_value(), dispatcher)
    finally:
        await engine.dispose()


async def purge_processed_updates(settings: Settings) -> None:
    engine = db.create_engine(settings.database_url)
    try:
        clock = await build_clock(settings, engine)
        await SqlUpdateLog(db.create_session_factory(engine), clock).purge()
    finally:
        await engine.dispose()


async def purge_deletion_tombstones(settings: Settings) -> None:
    engine = db.create_engine(settings.database_url)
    try:
        clock = await build_clock(settings, engine)
        await forget_old_tombstones(db.create_session_factory(engine), clock)
    finally:
        await engine.dispose()


async def close_days(settings: Settings) -> None:
    """Close the days that are over in each player's timezone."""
    engine = db.create_engine(settings.database_url)
    try:
        now = (await build_clock(settings, engine)).now()
        session_factory = db.create_session_factory(engine)
        end_of_day = build_end_of_day(session_factory, build_scores(session_factory))
        for player in await load_players_with_timezone(session_factory):
            today = now.astimezone(ZoneInfo(player.timezone)).date()
            try:
                await end_of_day.close_until(player.user_id, today)
            except Exception:
                # One player's trouble must not hold up the others; the next run tries again.
                log.exception("end_of_day.failed", user_id=player.user_id)
    finally:
        await engine.dispose()


async def send_reminders(settings: Settings) -> None:
    """Tell players in the morning about a Penalty Quest that is due."""
    if settings.telegram_bot_token is None:
        log.info("reminders.skipped", reason="TELEGRAM_BOT_TOKEN is not set")
        return
    engine = db.create_engine(settings.database_url)
    try:
        clock = await build_clock(settings, engine)
        session_factory = db.create_session_factory(engine)
        scores = build_scores(session_factory)
        async with telegram_sender(settings.telegram_bot_token.get_secret_value()) as send:
            reminder = PenaltyReminder(
                build_penalty_quests(session_factory, scores),
                scores,
                SqlSentReminders(session_factory),
                send,
                clock,
            )
            for player in await load_players_with_timezone(session_factory):
                for account in await load_accounts(session_factory, player.user_id):
                    if account.provider is not Provider.TELEGRAM:
                        continue
                    try:
                        await reminder.remind(player, account)
                    except Exception:
                        # As above: the others still get theirs, and the next run tries again.
                        log.exception("reminders.failed", user_id=player.user_id)
    finally:
        await engine.dispose()


def job_app(settings: Settings) -> App:
    return create_job_app(
        settings.database_url,
        {
            "platform": heartbeat.build_blueprint(),
            "backup": backup.build_blueprint(),
            "chat": build_cleanup_blueprint(lambda: purge_processed_updates(settings)),
            "identity": build_tombstone_cleanup_blueprint(
                lambda: purge_deletion_tombstones(settings)
            ),
            "quests": build_end_of_day_blueprint(lambda: close_days(settings)),
            "reminders": build_reminder_blueprint(lambda: send_reminders(settings)),
        },
    )


async def run_worker(settings: Settings) -> None:
    """Run background and periodic jobs until SIGINT or SIGTERM."""
    app = job_app(settings)
    async with app.open_async():
        log.info("worker.started")
        await app.run_worker_async()


def migrations_config(database_url: str) -> Config:
    config = Config()
    config.set_main_option("script_location", MIGRATIONS)
    config.attributes["database_url"] = database_url
    return config


def run_migrations(settings: Settings) -> None:
    """Upgrade the database schema, Procrastinate's included, to the newest migration."""
    command.upgrade(migrations_config(settings.database_url), "head")


async def reapply_deletions(settings: Settings, newer_database: str | None) -> int:
    """After a restore, purge deleted players again and return how many were removed.

    `newer_database` is the replaced database on the same server. Its tombstones cover
    deletions made after the backup was taken.
    """
    salt = settings.deletion_hash_salt
    if salt is None:
        raise ConfigurationError("`rankrise reapply-deletions` needs DELETION_HASH_SALT")
    newer = []
    if newer_database is not None:
        url = make_url(settings.database_url).set(database=newer_database)
        old_engine = db.create_engine(url.render_as_string(hide_password=False))
        try:
            newer = await load_tombstones(db.create_session_factory(old_engine))
        finally:
            await old_engine.dispose()
    engine = db.create_engine(settings.database_url)
    try:
        reapply = build_reapply_deletions(
            db.create_session_factory(engine), salt.get_secret_value()
        )
        return await reapply(newer)
    finally:
        await engine.dispose()


def back_up(settings: Settings) -> str:
    """Back up the database now and return the key of the uploaded dump."""
    if missing := backup.missing_settings(settings):
        raise ConfigurationError(f"`rankrise backup` needs {', '.join(missing)}")
    return backup.back_up(settings)


async def healthcheck(settings: Settings) -> None:
    """Raise if the database does not answer."""
    engine = db.create_engine(settings.database_url)
    try:
        await db.ping(engine)
    finally:
        await engine.dispose()


async def advance_dev_clock(settings: Settings, days: int) -> datetime:
    """Move the shared dev clock forward and return the new fake time."""
    if not settings.is_dev:
        raise ConfigurationError("`rankrise dev advance-day` only works when ENV=dev")
    if days < 1:
        raise ConfigurationError("--days must be at least 1")
    engine = db.create_engine(settings.database_url)
    try:
        offset = await dev_clock.advance(engine, timedelta(days=days))
    finally:
        await engine.dispose()
    return FakeClock(offset=offset).now()
