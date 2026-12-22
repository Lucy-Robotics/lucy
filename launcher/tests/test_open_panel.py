import os
import types

import pytest

from launcher import tui

URL = "http://localhost:4004"


def _state(ready):
    panel = types.SimpleNamespace(name="Control Panel", ready=ready, url=URL)
    return types.SimpleNamespace(get_by_id=lambda pkg_id: panel if pkg_id == "control_panel" else None)


@pytest.fixture
def browser(monkeypatch, tmp_path):
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr(tui.tempfile, "gettempdir", lambda: str(tmp_path))
    b = types.SimpleNamespace(opened=[], viewer=False)
    monkeypatch.setattr(tui, "open_link", lambda link: b.opened.append(link.url) or "Opened")
    monkeypatch.setattr(tui, "_panel_has_viewer", lambda url: b.viewer)
    return b


def _run(steps, opener=None):
    opener = opener or tui.PanelOpener()
    return opener, [opener.tick(_state(ready), t) for t, ready in steps]


def test_opens_once_after_the_grace_period(browser):
    _, msgs = _run([(100, False), (101, True), (103, True), (105.5, True), (110, True)])
    assert browser.opened == [URL] and msgs == [None, None, None, "Opened", None]


def test_keeps_a_tab_that_is_connected(browser):
    browser.viewer = True
    _, msgs = _run([(100, True), (105, True)])
    assert browser.opened == [] and msgs[-1] == f"Control panel already open in a tab: {URL}"


def test_a_tab_seen_even_in_a_short_run_is_trusted_while_it_sleeps(browser):
    _run([(100, True), (105, True)])  # first launch ever: opens
    browser.viewer = True
    _run([(200, True), (204, True)])  # 4 s run: the first check already saw the tab
    browser.viewer = False  # the tab on the other screen sleeps through the next launches
    _run([(300, True), (305, True), (315, True)])
    _run([(400, True), (405, True)])
    assert browser.opened == [URL]


def test_reopens_once_the_tab_was_closed(browser):
    browser.viewer = True
    _run([(100, True), (105, True)])
    browser.viewer = False
    _run([(200, True), (205, True), (230, True), (261, True)])  # a minute without a tab
    _run([(300, True), (305, True)])
    assert browser.opened == [URL]


def test_never_opens_on_ci(browser, monkeypatch):
    monkeypatch.setenv("CI", "true")
    _run([(100, True), (105, True)])
    assert browser.opened == []


def test_viewer_is_a_connection_to_the_panel_port(monkeypatch):
    out = "node 1 a 123u IPv6 0x1 0t0 TCP [::1]:4004->[::1]:54087 (ESTABLISHED)\n"
    monkeypatch.setattr(tui.subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout=out))
    assert tui._panel_has_viewer(URL)
    out = "node 1 a 124u IPv4 0x2 0t0 TCP 127.0.0.1:54088->127.0.0.1:9090 (ESTABLISHED)\n"
    assert not tui._panel_has_viewer(URL)


def test_a_tab_last_seen_long_before_this_launch_does_not_block_opening(browser):
    browser.viewer = True
    _run([(100, True), (105, True)])
    browser.viewer = False
    marker = tui._viewer_marker(URL)
    os.utime(marker, (105, 105))
    _run([(1000, True), (1005, True)])
    assert browser.opened == [URL]
