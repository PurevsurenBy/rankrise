import subprocess
from datetime import datetime

import pytest

from rankrise import cli
from rankrise.platform import backup
from rankrise.platform.config import get_settings
from rankrise.platform.object_storage import Bucket, UploadError


@pytest.fixture
def r2_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENV", "prod")
    monkeypatch.setenv("R2_ACCOUNT_ID", "account")
    monkeypatch.setenv("R2_ACCESS_KEY_ID", "key-id")
    monkeypatch.setenv("R2_SECRET_ACCESS_KEY", "secret")
    monkeypatch.setenv("R2_BUCKET", "rankrise-backups")
    monkeypatch.setenv("HC_PING_BACKUP", "https://hc-ping.com/backup")


@pytest.fixture
def events(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Uploads and pings, in order."""
    calls: list[str] = []

    def put(bucket: Bucket, key: str, body: bytes, now: datetime) -> None:
        calls.append(f"{bucket.endpoint}/{bucket.name}/{key.split('-')[0]} {body.decode()}")

    monkeypatch.setattr(backup, "dump_database", lambda url: b"dump")
    monkeypatch.setattr(backup, "put_object", put)
    monkeypatch.setattr(backup, "ping", calls.append)
    return calls


@pytest.mark.usefixtures("r2_env")
async def test_nightly_uploads_the_dump_then_pings(events: list[str]) -> None:
    await backup.nightly(timestamp=0)
    assert events == [
        "https://account.r2.cloudflarestorage.com/rankrise-backups/prod/rankrise dump",
        "https://hc-ping.com/backup",
    ]


async def test_nightly_is_skipped_without_r2(events: list[str]) -> None:
    await backup.nightly(timestamp=0)
    assert events == []


@pytest.mark.usefixtures("r2_env")
async def test_nightly_fails_when_r2_is_half_configured(
    monkeypatch: pytest.MonkeyPatch, events: list[str]
) -> None:
    monkeypatch.delenv("R2_BUCKET")
    with pytest.raises(backup.BackupError, match="backups need R2_BUCKET"):
        await backup.nightly(timestamp=0)
    assert events == []


@pytest.mark.usefixtures("r2_env")
def test_no_ping_when_the_upload_fails(monkeypatch: pytest.MonkeyPatch, events: list[str]) -> None:
    def refuse(*_: object) -> None:
        raise UploadError("HTTP 403")

    monkeypatch.setattr(backup, "put_object", refuse)
    assert cli.run(["backup"]) == 1
    assert events == []


@pytest.mark.usefixtures("r2_env", "events")
def test_backup_command_succeeds() -> None:
    assert cli.run(["backup"]) == 0


def test_backup_command_needs_r2(events: list[str]) -> None:
    assert cli.run(["backup"]) == 2
    assert events == []


def test_pg_dump_gets_the_password_through_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def run(
        args: list[str], *, env: dict[str, str], **_: object
    ) -> subprocess.CompletedProcess[bytes]:
        assert "p@ss" not in " ".join(args)
        assert (env["PGPASSWORD"], env["PGHOST"], env["PGPORT"]) == ("p@ss", "db", "5432")
        return subprocess.CompletedProcess(args, 0, stdout=b"PGDMP", stderr=b"")

    monkeypatch.setattr(subprocess, "run", run)
    assert backup.dump_database("postgresql+psycopg://u:p%40ss@db/rankrise") == b"PGDMP"


def test_a_failed_pg_dump_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    failed = subprocess.CompletedProcess([], 1, stdout=b"", stderr=b"version mismatch\n")
    monkeypatch.setattr(subprocess, "run", lambda *_, **__: failed)
    with pytest.raises(backup.BackupError, match="version mismatch"):
        backup.dump_database(get_settings().database_url)
