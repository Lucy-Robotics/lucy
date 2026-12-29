from types import SimpleNamespace

import pytest

from launcher import access_urls as module
from launcher.access_urls import access_urls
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
