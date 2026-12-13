from collections.abc import Iterator
from pathlib import Path

import pytest

from rankrise.platform.config import get_settings

SETTING_NAMES = (
    "ENV",
    "LOG_LEVEL",
    "TELEGRAM_BOT_TOKEN",
    "ADMIN_TELEGRAM_USER_ID",
    "APP_VERSION",
    "GIT_COMMIT",
)


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    """Never read a developer's backend/.env, and start every test from a clean environment."""
    monkeypatch.chdir(tmp_path)
    for name in SETTING_NAMES:
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def bot_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """The minimum configuration `rankrise bot` needs."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "42:SECRET-TOKEN")
    monkeypatch.setenv("ADMIN_TELEGRAM_USER_ID", "1001")
