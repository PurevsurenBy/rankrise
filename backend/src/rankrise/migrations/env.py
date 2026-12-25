import asyncio

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

# Import every module that defines tables so autogenerate sees them.
import rankrise.chat.adapters.telegram.orm
import rankrise.game.adapters.orm
import rankrise.identity.adapters.orm
import rankrise.platform.dev_clock
import rankrise.quests.adapters.orm  # noqa: F401
from rankrise.platform.config import get_settings
from rankrise.platform.db import Base

config = context.config
target_metadata = Base.metadata


def database_url() -> str:
    """`rankrise migrate` passes the URL in; the alembic CLI reads DATABASE_URL."""
    url = config.attributes.get("database_url")
    return url if isinstance(url, str) else get_settings().database_url


def include_object(
    obj: object, name: str | None, type_: str, reflected: bool, compare_to: object
) -> bool:
    """Procrastinate's tables come from its own SQL, not our models; autogenerate skips them."""
    return not (type_ == "table" and name is not None and name.startswith("procrastinate"))


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_object=include_object,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    engine = create_async_engine(database_url())
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    context.configure(url=database_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(run_async_migrations())
