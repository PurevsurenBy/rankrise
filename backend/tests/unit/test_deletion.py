import hashlib

import pytest

from rankrise import cli
from rankrise.identity.domain.deletion import IdentityHasher
from rankrise.identity.domain.model import PlatformAccount, Provider


def test_hash_is_salted_as_the_retention_doc_describes() -> None:
    account = PlatformAccount(Provider.TELEGRAM, "123")
    assert IdentityHasher("salt")(account) == hashlib.sha256(b"salttelegram:123").hexdigest()
    assert IdentityHasher("other")(account) != IdentityHasher("salt")(account)


def test_the_salt_does_not_show_in_logs() -> None:
    assert "my-salt" not in repr(IdentityHasher("my-salt"))


def test_reapply_deletions_needs_the_salt() -> None:
    assert cli.run(["reapply-deletions"]) == 2


def test_a_short_salt_is_refused(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DELETION_HASH_SALT", "tooshort")
    assert cli.run(["healthcheck"]) == 2
    error = capsys.readouterr().err
    assert "DELETION_HASH_SALT" in error
    assert "tooshort" not in error
