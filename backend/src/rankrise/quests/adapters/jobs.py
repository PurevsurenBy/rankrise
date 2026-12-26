from collections.abc import Awaitable, Callable

from procrastinate import Blueprint


def build_end_of_day_blueprint(close_days: Callable[[], Awaitable[None]]) -> Blueprint:
    """A fresh blueprint per job app: registering one renames its tasks in place."""

    async def run(timestamp: int) -> None:
        await close_days()

    blueprint = Blueprint()
    task = blueprint.task(name="close_days", queue="default", lock="quests:close_days")(run)
    # Every timezone's midnight falls on a quarter of an hour in UTC. A minute later, a tap
    # made just before midnight has been saved.
    blueprint.periodic(cron="1,16,31,46 * * * *")(task)
    return blueprint
