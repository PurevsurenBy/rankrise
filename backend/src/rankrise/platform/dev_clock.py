"""The dev clock's offset, stored in the database so the bot and the worker share it.

Only read when ENV=dev; `rankrise dev advance-day` moves it forward.
"""

from datetime import timedelta

from sqlalchemy import BigInteger, CheckConstraint, Column, Integer, Table, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise.platform.db import Base

dev_clock = Table(
    "dev_clock",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("offset_seconds", BigInteger, nullable=False, server_default="0"),
    CheckConstraint("id = 1", name="single_row"),
)


async def load_offset(engine: AsyncEngine) -> timedelta:
    async with engine.connect() as connection:
        seconds = await connection.scalar(select(dev_clock.c.offset_seconds))
    return timedelta(seconds=seconds or 0)


async def advance(engine: AsyncEngine, delta: timedelta) -> timedelta:
    """Move the shared offset forward and return the new offset."""
    if delta <= timedelta():
        raise ValueError("the dev clock only moves forward")
    async with engine.begin() as connection:
        seconds = await connection.scalar(
            update(dev_clock)
            .where(dev_clock.c.id == 1)
            .values(offset_seconds=dev_clock.c.offset_seconds + int(delta.total_seconds()))
            .returning(dev_clock.c.offset_seconds)
        )
    return timedelta(seconds=seconds or 0)
