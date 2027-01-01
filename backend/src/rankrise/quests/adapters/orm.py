from datetime import date

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, String
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from rankrise.platform.db import Base


class TaskExclusionsRow(Base):
    """What a player cannot do. An empty list means they were asked and can do everything."""

    __tablename__ = "task_exclusions"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    task_keys: Mapped[list[str]] = mapped_column(ARRAY(String(64)))


class PlayerEquipmentRow(Base):
    """What a player has at home. An empty list means they were asked and have nothing."""

    __tablename__ = "player_equipment"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    equipment_keys: Mapped[list[str]] = mapped_column(ARRAY(String(64)))


class PlayerFitnessRow(Base):
    """How fit a player says they are. No row means they were not asked yet."""

    __tablename__ = "player_fitness"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    strength: Mapped[str] = mapped_column(String(16))
    endurance: Mapped[str] = mapped_column(String(16))


class DailyTasksRow(Base):
    """What a player's day began with: the tasks to pick from and the ones of the day before."""

    __tablename__ = "daily_tasks"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    targets: Mapped[dict[str, int]] = mapped_column(JSONB)
    yesterday: Mapped[list[str]] = mapped_column(ARRAY(String(64)))


class TaskProgressRow(Base):
    """A player's total for one task on one of their local days."""

    __tablename__ = "task_progress"
    __table_args__ = (CheckConstraint("done >= 0", name="done_not_negative"),)

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    task_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    done: Mapped[int]


class PenaltyQuestRow(Base):
    """A Penalty Quest due by the end of a local day."""

    __tablename__ = "penalty_quests"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    task_key: Mapped[str] = mapped_column(String(64))
    target: Mapped[int]
    done: Mapped[int]


class ClosedDaysRow(Base):
    """How far the end-of-day job got with a player's days."""

    __tablename__ = "closed_days"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    through: Mapped[date] = mapped_column(Date)
    missed_in_a_row: Mapped[int] = mapped_column(server_default="0")
