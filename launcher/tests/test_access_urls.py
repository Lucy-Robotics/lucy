from types import SimpleNamespace

import pytest

from launcher import access_urls as module
from launcher.access_urls import access_urls, reachable
from launcher.tui import _fit as fit

LOCAL = "https://localhost:4004"
LAN = "https://10.0.0.5:4004"


def _pkg(pkg_id="control_panel"):
    return SimpleNamespace(id=pkg_id, url=LOCAL)


@pytest.fixture(autouse=True)
def lan(monkeypatch):
    monkeypatch.setattr(module, "network_ips", lambda: ["10.0.0.5"])


def test_the_panel_lists_each_address_after_localhost():
    assert access_urls(_pkg()) == [LOCAL, LAN]





def test_other_packages_keep_their_one_url():
    assert access_urls(_pkg("api")) == [LOCAL]


def test_urls_cut_at_the_terminal_edge_end_with_dots():
    label = f" ({LOCAL}  {LAN})"
    assert fit(label, 100) == label
    assert fit(label, 30) == f" ({LOCAL}  h..."


@pytest.mark.parametrize(
    "ip, expected",
    [("192.168.1.20", True), ("100.85.90.5", True), ("127.0.1.1", False), ("172.17.0.1", False)],
)
def test_loopback_and_container_bridges_are_not_reachable(ip, expected):
    assert reachable(ip) is expected
