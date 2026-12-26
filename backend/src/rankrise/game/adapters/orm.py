from datetime import date

from sqlalchemy import BigInteger, Date, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from rankrise.platform.db import Base


class RestDayRow(Base):
    """A local day on which a player rests: it does not break their streak."""

    __tablename__ = "rest_days"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    cover: Mapped[str] = mapped_column(String(16))


class XpAwardRow(Base):
    """XP for one task, or for the full clear, of a player's local day."""

    __tablename__ = "xp_awards"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    source: Mapped[str] = mapped_column(String(64), primary_key=True)
    xp: Mapped[int]
    stat: Mapped[str | None] = mapped_column(String(16))
