from collections.abc import Iterator
from pathlib import Path

import pytest

from rankrise.platform.config import get_settings
from tests.telegram_fakes import bot, session  # noqa: F401  # shared fixtures

SETTING_NAMES = (
    "ENV",
    "LOG_LEVEL",
    "DATABASE_URL",
    "DEFAULT_TIMEZONE",
    "TELEGRAM_BOT_TOKEN",
    "ADMIN_TELEGRAM_USER_ID",
    "DELETION_HASH_SALT",
    "HC_PING_HEARTBEAT",
    "HC_PING_BACKUP",
    "R2_ACCOUNT_ID",
    "R2_ACCESS_KEY_ID",
    "R2_SECRET_ACCESS_KEY",
    "R2_BUCKET",
    "APP_VERSION",
    "GIT_COMMIT",
)

# Unit tests never connect; this only satisfies the required setting.
UNIT_DATABASE_URL = "postgresql+psycopg://rankrise:rankrise@localhost:5432/rankrise"


@pytest.fixture(autouse=True)
def isolated_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, request: pytest.FixtureRequest
) -> Iterator[None]:
    """Never read a developer's backend/.env, and start every test from a clean environment."""
    monkeypatch.chdir(tmp_path)
    for name in SETTING_NAMES:
        monkeypatch.delenv(name, raising=False)
    if "integration" not in request.keywords:
        monkeypatch.setenv("DATABASE_URL", UNIT_DATABASE_URL)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def bot_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """The extra configuration `rankrise bot` needs."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "42:SECRET-TOKEN")
    monkeypatch.setenv("ADMIN_TELEGRAM_USER_ID", "1001")
