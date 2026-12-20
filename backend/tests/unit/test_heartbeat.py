import pytest

from rankrise.platform import heartbeat


@pytest.fixture
def pings(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []
    monkeypatch.setattr(heartbeat, "ping", calls.append)
    return calls


async def test_heartbeat_pings_when_configured(
    monkeypatch: pytest.MonkeyPatch, pings: list[str]
) -> None:
    monkeypatch.setenv("HC_PING_HEARTBEAT", "https://hc-ping.com/abc")
    await heartbeat.heartbeat(timestamp=0)
    assert pings == ["https://hc-ping.com/abc"]


async def test_heartbeat_is_quiet_without_a_url(pings: list[str]) -> None:
    await heartbeat.heartbeat(timestamp=0)
    assert pings == []
