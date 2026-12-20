"""Worker heartbeat: proves every 5 minutes that the worker, and so the Pi, is alive."""

import asyncio
import urllib.request

import structlog
from procrastinate import Blueprint

from rankrise.platform.config import get_settings

log = structlog.get_logger(__name__)

PING_TIMEOUT_SECONDS = 10


def ping(url: str) -> None:
    """GET the healthchecks.io ping URL. Kept separate so tests can replace it."""
    request = urllib.request.Request(url, method="GET")  # noqa: S310  # URL comes from our own config
    with urllib.request.urlopen(request, timeout=PING_TIMEOUT_SECONDS):  # noqa: S310
        pass


async def heartbeat(timestamp: int) -> None:
    """Ping HC_PING_HEARTBEAT when it is set; healthchecks.io alerts when pings stop."""
    settings = get_settings()
    if settings.hc_ping_heartbeat is None:
        log.info("heartbeat", scheduled_at=timestamp, pinged=False)
        return
    await asyncio.to_thread(ping, str(settings.hc_ping_heartbeat))
    log.info("heartbeat", scheduled_at=timestamp, pinged=True)


def build_blueprint() -> Blueprint:
    """A fresh blueprint per job app: registering one renames its tasks in place."""
    blueprint = Blueprint()
    task = blueprint.task(name="heartbeat", queue="default")(heartbeat)
    blueprint.periodic(cron="*/5 * * * *")(task)
    return blueprint
