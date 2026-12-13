import json

import pytest
import structlog

from rankrise import bootstrap, cli
from rankrise.platform.config import Settings


def test_parser_knows_bot() -> None:
    assert cli.build_parser().parse_args(["bot"]).command == "bot"


def test_bot_refuses_to_start_without_config(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.run(["bot"]) == 2
    err = capsys.readouterr().err
    assert "TELEGRAM_BOT_TOKEN" in err
    assert "ADMIN_TELEGRAM_USER_ID" in err


def test_config_error_does_not_leak_the_token(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "42:SECRET-TOKEN")
    assert cli.run(["bot"]) == 2
    assert "SECRET-TOKEN" not in capsys.readouterr().err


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
