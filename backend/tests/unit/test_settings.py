from pathlib import Path

import pytest
from pydantic import ValidationError

from rankrise.platform.config import Settings, describe_errors, get_settings


@pytest.mark.usefixtures("bot_env")
def test_defaults() -> None:
    settings = get_settings()
    assert settings.env == "dev"
    assert settings.log_level == "INFO"
    assert settings.admin_telegram_user_id == 1001
    assert settings.git_commit == "unknown"


@pytest.mark.usefixtures("bot_env")
def test_token_is_hidden_in_repr() -> None:
    settings = get_settings()
    assert "SECRET-TOKEN" not in repr(settings)
    assert settings.telegram_bot_token.get_secret_value() == "42:SECRET-TOKEN"


@pytest.mark.usefixtures("bot_env")
def test_log_level_is_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_LEVEL", "debug")
    assert get_settings().log_level == "DEBUG"


def test_reads_dotenv_in_working_directory(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("TELEGRAM_BOT_TOKEN=42:FROM-FILE\nADMIN_TELEGRAM_USER_ID=7\n")
    settings = get_settings()
    assert settings.admin_telegram_user_id == 7


def test_missing_settings_are_named_without_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "42:SECRET-TOKEN")
    with pytest.raises(ValidationError) as caught:
        Settings()
    message = describe_errors(caught.value)
    assert "ADMIN_TELEGRAM_USER_ID" in message
    assert "SECRET-TOKEN" not in message


def test_invalid_env_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENV", "production")
    with pytest.raises(ValidationError) as caught:
        Settings(telegram_bot_token="42:x", admin_telegram_user_id=1)
    assert describe_errors(caught.value).startswith("ENV:")
