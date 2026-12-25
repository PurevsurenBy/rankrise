"""Public interface of the game context."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.game.adapters.repository import SqlAwardRepository
from rankrise.game.application.scores import Profile, Scores, Settlement
from rankrise.game.domain.awards import TaskResult
from rankrise.game.domain.levels import Level

__all__ = ["Level", "Profile", "Settlement", "TaskResult", "build_scores"]


def build_scores(session_factory: async_sessionmaker[AsyncSession]) -> Scores:
    return Scores(SqlAwardRepository(session_factory))
