import json

import pytest
import structlog

from rankrise import bootstrap, cli
from rankrise.platform.config import Settings, get_settings


def test_parser_knows_every_command() -> None:
    parser = cli.build_parser()
    for name in ("bot", "worker", "migrate", "backup", "healthcheck"):
        args = parser.parse_args([name])
        assert args.command == name
        assert args.handler is cli.COMMANDS[name][0]
    dev = parser.parse_args(["dev", "advance-day", "--days", "3"])
    assert (dev.command, dev.dev_command, dev.days) == ("dev", "advance-day", 3)
    assert dev.handler is cli.advance_day


def test_worker_runs_with_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Settings] = []

    async def fake_run_worker(settings: Settings) -> None:
        seen.append(settings)

    monkeypatch.setattr(bootstrap, "run_worker", fake_run_worker)
    assert cli.run(["worker"]) == 0
    assert len(seen) == 1


def test_advance_day_refuses_outside_dev(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("ENV", "prod")
    assert cli.run(["dev", "advance-day"]) == 2
    assert "only works when ENV=dev" in capsys.readouterr().out


def test_advance_day_rejects_non_positive_days(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.run(["dev", "advance-day", "--days", "0"]) == 2
    assert "at least 1" in capsys.readouterr().out


def test_invalid_configuration_goes_to_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DATABASE_URL")
    assert cli.run(["migrate"]) == 2
    assert "DATABASE_URL" in capsys.readouterr().err


def test_bot_needs_token_and_admin(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.run(["bot"]) == 2
    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert line["event"] == "config.error"
    assert "TELEGRAM_BOT_TOKEN and ADMIN_TELEGRAM_USER_ID" in line["error"]


def test_bot_names_only_what_is_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "42:SECRET-TOKEN")
    assert cli.run(["bot"]) == 2
    out = capsys.readouterr().out
    assert "needs ADMIN_TELEGRAM_USER_ID" in out
    assert "SECRET-TOKEN" not in out


@pytest.mark.usefixtures("bot_env")
def test_bot_runs_with_settings_and_logs_json(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("APP_VERSION", "9.9.9")
    monkeypatch.setenv("GIT_COMMIT", "deadbeef")
    seen: list[Settings] = []

    async def fake_run_bot(settings: Settings) -> None:
        seen.append(settings)
        structlog.get_logger("test").info("fake.bot")

    monkeypatch.setattr(bootstrap, "run_bot", fake_run_bot)

    assert cli.run(["bot"]) == 0
    assert [s.admin_telegram_user_id for s in seen] == [1001]
    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert line["event"] == "fake.bot"
    assert (line["process"], line["version"], line["commit"]) == ("bot", "9.9.9", "deadbeef")


def test_migrate_runs_migrations(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    monkeypatch.setattr(bootstrap, "run_migrations", lambda s: seen.append(s.database_url))
    assert cli.run(["migrate"]) == 0
    assert seen == [get_settings().database_url]


def test_healthcheck_fails_when_database_does_not_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def unreachable(_: Settings) -> None:
        raise OSError("connection refused")

    monkeypatch.setattr(bootstrap, "healthcheck", unreachable)
    assert cli.run(["healthcheck"]) == 1


def test_admin_accounts() -> None:
    assert bootstrap.admin_accounts(get_settings()) == frozenset()
