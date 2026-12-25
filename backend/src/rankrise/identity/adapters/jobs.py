from collections.abc import Awaitable, Callable

import structlog
from procrastinate import Blueprint

log = structlog.get_logger(__name__)


def build_tombstone_cleanup_blueprint(purge: Callable[[], Awaitable[None]]) -> Blueprint:
    """A fresh blueprint per job app: registering one renames its tasks in place."""

    async def cleanup(timestamp: int) -> None:
        await purge()
        log.info("deletion_tombstones.purged", scheduled_at=timestamp)

    blueprint = Blueprint()
    task = blueprint.task(name="purge_deletion_tombstones", queue="default")(cleanup)
    blueprint.periodic(cron="45 3 * * *")(task)  # 03:45 UTC, after the backup
    return blueprint
