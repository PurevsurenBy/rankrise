from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from rankrise.platform.db import Base


class TaskExclusionsRow(Base):
    """What a player cannot do. An empty list means they were asked and can do everything."""

    __tablename__ = "task_exclusions"
    __table_args__ = (CheckConstraint("cardinality(task_keys) <= 4", name="at_most_four"),)

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    task_keys: Mapped[list[str]] = mapped_column(ARRAY(String(64)))
