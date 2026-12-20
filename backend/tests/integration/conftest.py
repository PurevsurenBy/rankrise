import os
from collections.abc import AsyncIterator, Iterator

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from rankrise import bootstrap
from rankrise.platform import db
from rankrise.platform.config import Settings, get_settings

POSTGRES_IMAGE = "postgres:18.7-alpine"  # same as compose.yaml and deploy/compose.yaml


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Everything under tests/integration/ is an integration test."""
    for item in items:
        if "/integration/" in str(item.path):
            item.add_marker(pytest.mark.integration)


def docker_available() -> bool:
    try:
        import docker

        docker.from_env().ping()
    except Exception:
        return False
    return True


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """A throwaway Postgres for the whole run, migrated to the newest schema."""
    if not docker_available():
        if os.environ.get("CI"):
            pytest.fail("Docker is required for integration tests in CI")
        pytest.skip("Docker is not available; integration tests skipped")

    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer(POSTGRES_IMAGE, driver="psycopg") as postgres:
        url: str = postgres.get_connection_url()
        bootstrap.run_migrations(Settings(_env_file=None, database_url=url))
        yield url


@pytest.fixture
def settings(database_url: str, monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setenv("DATABASE_URL", database_url)
    get_settings.cache_clear()
    return get_settings()


@pytest.fixture
async def engine(settings: Settings) -> AsyncIterator[AsyncEngine]:
    engine = db.create_engine(settings.database_url)
    yield engine
    await engine.dispose()
