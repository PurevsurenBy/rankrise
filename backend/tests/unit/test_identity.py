from datetime import UTC, datetime

from rankrise.identity.application.register import RegisterPlayer, RegistrationOutcome
from rankrise.identity.domain.model import AccessPolicy, PlatformAccount, Player, Provider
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


def make_register(players: InMemoryPlayers) -> RegisterPlayer:
    return RegisterPlayer(
        players, AccessPolicy(frozenset({ADMIN})), FakeClock(NOW), "Asia/Ulaanbaatar"
    )


def test_policy_lets_only_admins_register() -> None:
    policy = AccessPolicy(frozenset({ADMIN}))
    assert policy.may_register(ADMIN)
    assert not policy.may_register(STRANGER)
    assert not policy.may_register(PlatformAccount(Provider.DISCORD, "1"))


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
