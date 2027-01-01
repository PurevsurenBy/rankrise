from datetime import UTC, datetime, timedelta

from rankrise.identity.application.invite import CreateInvite
from rankrise.identity.application.register import RegisterPlayer, RegistrationOutcome
from rankrise.identity.domain.model import (
    AccessPolicy,
    Invite,
    PlatformAccount,
    Player,
    Provider,
)
from rankrise.platform.clock import FakeClock

ADMIN = PlatformAccount(Provider.TELEGRAM, "1")
STRANGER = PlatformAccount(Provider.TELEGRAM, "2")
NOW = datetime(2026, 12, 20, tzinfo=UTC)


class InMemoryPlayers:
    def __init__(self) -> None:
        self.by_account: dict[PlatformAccount, Player] = {}
        self.created_at: list[datetime] = []

    async def find_by_account(self, account: PlatformAccount) -> Player | None:
        return self.by_account.get(account)

    async def create(
        self, account: PlatformAccount, display_name: str, timezone: str, now: datetime
    ) -> Player:
        player = Player(len(self.by_account) + 1, display_name, timezone)
        self.by_account[account] = player
        self.created_at.append(now)
        return player

    async def create_with_invite(
        self, code: str, account: PlatformAccount, display_name: str, timezone: str, now: datetime
    ) -> Player | None:
        if code != "good":
            return None
        return await self.create(account, display_name, timezone, now)

    async def set_timezone(self, account: PlatformAccount, timezone: str) -> Player | None:
        raise NotImplementedError


class InMemoryInvites:
    def __init__(self) -> None:
        self.added: list[Invite] = []

    async def add(self, invite: Invite, now: datetime) -> None:
        self.added.append(invite)


def make_register(players: InMemoryPlayers) -> RegisterPlayer:
    return RegisterPlayer(
        players, AccessPolicy(frozenset({ADMIN})), FakeClock(NOW), "Asia/Ulaanbaatar"
    )


def test_policy_knows_the_admins() -> None:
    policy = AccessPolicy(frozenset({ADMIN}))
    assert policy.is_admin(ADMIN)
    assert not policy.is_admin(STRANGER)
    assert not policy.is_admin(PlatformAccount(Provider.DISCORD, "1"))


async def test_admin_registers_once_then_returns() -> None:
    players = InMemoryPlayers()
    register = make_register(players)

    first = await register(ADMIN, "Purev")
    second = await register(ADMIN, "Purev renamed")

    assert first.outcome is RegistrationOutcome.REGISTERED
    assert first.player == Player(1, "Purev", "Asia/Ulaanbaatar")
    assert second.outcome is RegistrationOutcome.RETURNING
    assert second.player == first.player
    assert players.created_at == [NOW]


async def test_stranger_is_not_invited() -> None:
    players = InMemoryPlayers()
    result = await make_register(players)(STRANGER, "Someone")
    assert result.outcome is RegistrationOutcome.NOT_INVITED
    assert result.player is None
    assert players.by_account == {}


async def test_stranger_registers_with_a_good_code_only() -> None:
    players = InMemoryPlayers()
    register = make_register(players)

    refused = await register(STRANGER, "Eve", "bad")
    assert (refused.outcome, refused.player) == (RegistrationOutcome.INVALID_INVITE, None)

    accepted = await register(STRANGER, "Eve", "good")
    assert accepted.outcome is RegistrationOutcome.REGISTERED
    assert (await register(STRANGER, "Eve")).outcome is RegistrationOutcome.RETURNING


async def test_only_admins_create_invites() -> None:
    invites = InMemoryInvites()
    create = CreateInvite(invites, AccessPolicy(frozenset({ADMIN})), FakeClock(NOW))

    assert await create(STRANGER) is None
    assert await create(STRANGER, group=True) is None
    first, second = await create(ADMIN), await create(ADMIN)

    assert first is not None
    assert second is not None
    assert first.code != second.code
    assert (first.expires_at, first.max_players) == (NOW + timedelta(days=7), 1)

    group = await create(ADMIN, group=True)
    assert group is not None
    assert (group.expires_at, group.max_players) == (NOW + timedelta(days=90), 30)
    assert invites.added == [first, second, group]
