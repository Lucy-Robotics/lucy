import pytest

from launcher import network_ips as module


@pytest.fixture
def addresses(monkeypatch):
    def set_addresses(lan, tailscale, hostname):
        routes = {module.LAN_PEER: lan, module.TAILSCALE_PEER: tailscale}
        monkeypatch.setattr(module, "_route_ip", routes.get)
        monkeypatch.setattr(module, "_hostname_ips", lambda: hostname)
        module.network_ips.cache_clear()
        return module.network_ips()

    yield set_addresses
    module.network_ips.cache_clear()


def test_a_wifi_in_the_docker_range_is_listed(addresses):
    assert addresses(["172.28.45.160"], ["172.28.45.160"], ["127.0.0.1", "172.17.0.1"]) == ["172.28.45.160"]


def test_the_tailscale_address_follows_the_lan_one(addresses):
    assert addresses(["10.0.0.5"], ["100.85.90.5"], ["10.0.0.5"]) == ["10.0.0.5", "100.85.90.5"]


def test_without_a_network_nothing_is_listed(addresses):
    assert addresses([], [], ["127.0.0.1"]) == []


@pytest.mark.parametrize(
    "ip, expected",
    [
        ("192.168.1.20", True),
        ("100.85.90.5", True),
        ("127.0.1.1", False),
        ("169.254.10.20", False),
        ("172.17.0.1", False),
    ],
)
def test_loopback_link_local_and_container_bridges_are_not_reachable(ip, expected):
    assert module.reachable(ip) is expected
