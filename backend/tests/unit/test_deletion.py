import hashlib
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest

from rankrise import cli
from rankrise.identity.application.delete import DeletePlayer, DeletionOutcome
from rankrise.identity.domain.deletion import IdentityHasher, Tombstone
from rankrise.identity.domain.model import PlatformAccount, Provider
from rankrise.platform.clock import FakeClock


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


class InMemoryDeletions:
    def __init__(self, *accounts: PlatformAccount) -> None:
        self.registered = set(accounts)

    async def is_registered(self, account: PlatformAccount) -> bool:
        return account in self.registered

    async def delete(self, account: PlatformAccount, hasher: IdentityHasher, now: datetime) -> bool:
        self.registered.remove(account)
        return True

    async def add_tombstones(self, tombstones: Sequence[Tombstone]) -> None:
        raise NotImplementedError

    async def purge_tombstoned(self, hasher: IdentityHasher) -> int:
        raise NotImplementedError


async def test_confirming_counts_only_shortly_after_the_players_own_request() -> None:
    anna, ben = PlatformAccount(Provider.TELEGRAM, "1"), PlatformAccount(Provider.TELEGRAM, "2")
    players = InMemoryDeletions(anna, ben)
    clock = FakeClock(datetime(2026, 12, 24, tzinfo=UTC))
    delete = DeletePlayer(players, clock, IdentityHasher("salt"))

    await delete(ben, confirmed=False)
    # Without a request of her own, Anna only gets the warning, which counts as the request.
    assert await delete(anna, confirmed=True) is DeletionOutcome.NEEDS_CONFIRMATION
    clock.advance(timedelta(minutes=10, seconds=1))
    assert await delete(anna, confirmed=True) is DeletionOutcome.NEEDS_CONFIRMATION
    assert players.registered == {anna, ben}

    clock.advance(timedelta(minutes=10))
    assert await delete(anna, confirmed=True) is DeletionOutcome.DELETED
    assert players.registered == {ben}
