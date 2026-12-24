"""Nightly database backup: pg_dump to a private Cloudflare R2 bucket (docs/pi-setup.md)."""

import asyncio
import os
import subprocess

import structlog
from procrastinate import Blueprint, RetryStrategy
from sqlalchemy.engine import make_url

from rankrise.platform.clock import SystemClock
from rankrise.platform.config import Settings, get_settings
from rankrise.platform.heartbeat import ping
from rankrise.platform.object_storage import Bucket, put_object

log = structlog.get_logger(__name__)

DUMP_TIMEOUT_SECONDS = 600
R2_SETTINGS = ("r2_account_id", "r2_access_key_id", "r2_secret_access_key", "r2_bucket")


class BackupError(Exception):
    """The backup could not be made."""


def missing_settings(settings: Settings) -> list[str]:
    return [name.upper() for name in R2_SETTINGS if getattr(settings, name) is None]


def r2_bucket(settings: Settings) -> Bucket:
    if (
        settings.r2_account_id is None
        or settings.r2_access_key_id is None
        or settings.r2_secret_access_key is None
        or settings.r2_bucket is None
    ):
        raise BackupError(f"backups need {', '.join(missing_settings(settings))}")
    return Bucket(
        endpoint=f"https://{settings.r2_account_id}.r2.cloudflarestorage.com",
        name=settings.r2_bucket,
        access_key_id=settings.r2_access_key_id,
        secret_access_key=settings.r2_secret_access_key,
    )


def dump_database(database_url: str) -> bytes:
    """The whole database in pg_dump's compressed custom format, for pg_restore.

    Held in memory: the containers' disk is read-only and the database is small.
    """
    url = make_url(database_url)
    # Passed as environment variables so the password never shows in the process list.
    connection = {
        "PGHOST": url.host,
        "PGPORT": str(url.port or 5432),
        "PGUSER": url.username,
        "PGPASSWORD": url.password,
        "PGDATABASE": url.database,
    }
    env = os.environ | {name: value for name, value in connection.items() if value}
    result = subprocess.run(
        ["pg_dump", "--format=custom", "--no-password"],  # noqa: S607  # found on PATH
        env=env,
        capture_output=True,
        timeout=DUMP_TIMEOUT_SECONDS,
        check=False,
    )
    if result.returncode != 0:
        raise BackupError(f"pg_dump failed: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def back_up(settings: Settings) -> str:
    """Dump, upload and ping HC_PING_BACKUP. Returns the key of the new object."""
    bucket = r2_bucket(settings)
    # Real time even in dev: storage rejects requests signed with a shifted clock.
    clock = SystemClock()
    key = f"{settings.env}/rankrise-{clock.now():%Y%m%dT%H%M%SZ}.dump"
    dump = dump_database(settings.database_url)
    put_object(bucket, key, dump, clock.now())
    log.info("backup.done", key=key, bytes=len(dump))
    if settings.hc_ping_backup is not None:
        ping(str(settings.hc_ping_backup))
    return key


async def nightly(timestamp: int) -> None:
    """Back up when R2 is configured. A half-filled configuration fails instead of skipping."""
    settings = get_settings()
    if len(missing_settings(settings)) == len(R2_SETTINGS):
        log.info("backup.skipped", scheduled_at=timestamp, reason="R2 is not configured")
        return
    await asyncio.to_thread(back_up, settings)


def build_blueprint() -> Blueprint:
    """A fresh blueprint per job app: registering one renames its tasks in place."""
    blueprint = Blueprint()
    retry = RetryStrategy(max_attempts=3, wait=600)
    task = blueprint.task(name="nightly", queue="default", retry=retry)(nightly)
    blueprint.periodic(cron="0 3 * * *")(task)  # 03:00 UTC
    return blueprint
