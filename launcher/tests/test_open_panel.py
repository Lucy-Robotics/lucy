import types

import pytest

import Lucy
from launcher import tui

URL = "http://localhost:4004"


def _state(ready):
    panel = types.SimpleNamespace(name="Control Panel", ready=ready, url=URL)
    return types.SimpleNamespace(get_by_id=lambda pkg_id: panel if pkg_id == "control_panel" else None)


@pytest.fixture
def opened(monkeypatch):
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("LUCY_NO_OPEN", raising=False)
    urls = []
    monkeypatch.setattr(tui, "open_link", lambda link: urls.append(link.url) or "Opened")
    return urls


def _run(*ready):
    opener = tui.PanelOpener()
    return [opener.tick(_state(r)) for r in ready]


def test_opens_once_when_the_panel_is_ready(opened):
    assert _run(False, True, True) == [None, "Opened", None]
    assert opened == [URL]


def test_does_not_open_again_after_a_restart_in_the_same_run(opened):
    _run(True, False, True)
    assert opened == [URL]


def test_no_open_opens_nothing(opened, monkeypatch):
    assert Lucy.parse_args(["--no-open"]).no_open
    monkeypatch.setenv("LUCY_NO_OPEN", "1")
    _run(True)
    assert opened == []


def test_never_opens_on_ci(opened, monkeypatch):
    monkeypatch.setenv("CI", "true")
    _run(True)
    assert opened == []
