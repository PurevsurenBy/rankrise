from pathlib import Path

import pytest
from pydantic import ValidationError

from rankrise.platform.config import Settings, describe_errors, get_settings


def test_defaults() -> None:
    settings = get_settings()
    assert settings.env == "dev"
    assert settings.log_level == "INFO"
    assert settings.default_timezone == "UTC"
    assert settings.telegram_bot_token is None
    assert settings.git_commit == "unknown"
    assert settings.hc_ping_heartbeat is None
    assert settings.is_dev


@pytest.mark.usefixtures("bot_env")
def test_token_is_hidden_in_repr() -> None:
    settings = get_settings()
    assert "SECRET-TOKEN" not in repr(settings)
    assert settings.telegram_bot_token is not None
    assert settings.telegram_bot_token.get_secret_value() == "42:SECRET-TOKEN"
    assert settings.admin_telegram_user_id == 1001


def test_log_level_is_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_LEVEL", "debug")
    assert get_settings().log_level == "DEBUG"


def test_reads_dotenv_in_working_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL")
    (tmp_path / ".env").write_text(
        "DATABASE_URL=postgresql+psycopg://u:p@db:5432/x\nADMIN_TELEGRAM_USER_ID=7\n"
    )
    settings = get_settings()
    assert settings.database_url == "postgresql+psycopg://u:p@db:5432/x"
    assert settings.admin_telegram_user_id == 7


def test_database_url_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(ValidationError) as caught:
        Settings()
    assert describe_errors(caught.value).startswith("DATABASE_URL:")


def test_database_url_must_use_psycopg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:SECRET-PASSWORD@db/x")
    with pytest.raises(ValidationError) as caught:
        Settings()
    message = describe_errors(caught.value)
    assert "postgresql+psycopg://" in message
    assert "SECRET-PASSWORD" not in message


def test_unknown_timezone_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEFAULT_TIMEZONE", "Mars/Olympus")
    with pytest.raises(ValidationError) as caught:
        Settings()
    assert "Mars/Olympus" in describe_errors(caught.value)


def test_invalid_env_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENV", "production")
    with pytest.raises(ValidationError) as caught:
        Settings()
    assert describe_errors(caught.value).startswith("ENV:")


def test_heartbeat_url_must_be_a_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HC_PING_HEARTBEAT", "not a url")
    with pytest.raises(ValidationError) as caught:
        Settings()
    assert describe_errors(caught.value).startswith("HC_PING_HEARTBEAT:")
