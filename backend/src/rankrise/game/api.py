"""Public interface of the game context."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rankrise.game.adapters.repository import SqlAwardRepository, SqlRestRepository
from rankrise.game.application.rest import Rest
from rankrise.game.application.scores import Profile, Scores, Settlement
from rankrise.game.domain.awards import PENALTY_CLEAR_XP, TaskResult
from rankrise.game.domain.levels import Level
from rankrise.game.domain.rest import SHIELDS_PER_WEEK, Cover, RestStatus

__all__ = [
    "PENALTY_CLEAR_XP",
    "SHIELDS_PER_WEEK",
    "Cover",
    "Level",
    "Profile",
    "RestStatus",
    "Settlement",
    "TaskResult",
    "build_rest",
    "build_scores",
]


def build_scores(session_factory: async_sessionmaker[AsyncSession]) -> Scores:
    return Scores(SqlAwardRepository(session_factory), SqlRestRepository(session_factory))


def build_rest(session_factory: async_sessionmaker[AsyncSession]) -> Rest:
    return Rest(SqlRestRepository(session_factory), SqlAwardRepository(session_factory))
