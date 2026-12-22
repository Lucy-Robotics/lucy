"""Tests for Lucy.py's first-run screen keys and arguments."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

import Lucy  # noqa: E402


class _StubCurses:
    """Just the surface the first-run screen touches."""
    KEY_UP, KEY_DOWN = 259, 258
    A_BOLD, A_DIM, A_NORMAL = 1, 2, 0
    COLOR_CYAN = 6

    def __init__(self): self.escdelay = None
    def set_escdelay(self, ms): self.escdelay = ms
    def curs_set(self, _): pass
    def start_color(self): pass
    def use_default_colors(self): pass
    def init_pair(self, *_): pass


class _StubScreen:
    def __init__(self, keys, size=(24, 80)):
        self._keys = list(keys)
        self._size = size
        self.written = []

    def getmaxyx(self): return self._size
    def clear(self): pass
    def refresh(self): pass
    def nodelay(self, _): pass
    def timeout(self, _): pass
    def addstr(self, _y, _x, text, *_): self.written.append(text)
    def getch(self): return self._keys.pop(0)


@pytest.fixture
def stub_curses(monkeypatch):
    stub = _StubCurses()
    monkeypatch.setattr(Lucy, "curses", stub)
    return stub


@pytest.mark.parametrize("key", [ord("q"), ord("Q"), 27])
def test_quit_keys_close_the_first_run_screen(stub_curses, key):
    assert Lucy.not_installed_screen(_StubScreen([key])) is False


@pytest.mark.parametrize("key", [ord("\n"), ord("\r")])
def test_enter_installs(stub_curses, key):
    assert Lucy.not_installed_screen(_StubScreen([key])) is True


def test_first_run_screen_fits_the_minimum_terminal_width(stub_curses):
    screen = _StubScreen([ord("q")])
    Lucy.not_installed_screen(screen)
    assert max(len(line) for line in screen.written) <= Lucy.MIN_TERM_WIDTH


def test_other_keys_keep_the_first_run_screen_open(stub_curses):
    assert Lucy.not_installed_screen(_StubScreen([ord(" "), 258, ord("q")])) is False


def test_escape_delay_is_shortened(stub_curses):
    """ncurses defaults to 1000 ms, which makes ESC feel frozen next to q."""
    Lucy.not_installed_screen(_StubScreen([ord("q")]))
    assert stub_curses.escdelay == Lucy.ESCAPE_DELAY_MS
    assert 0 < Lucy.ESCAPE_DELAY_MS <= 100


def test_escape_delay_is_optional(monkeypatch):
    """Builds without set_escdelay must still run the screen."""
    stub = _StubCurses()
    monkeypatch.delattr(_StubCurses, "set_escdelay")
    monkeypatch.setattr(Lucy, "curses", stub)
    assert Lucy.not_installed_screen(_StubScreen([ord("q")])) is False


@pytest.mark.parametrize("value, session", [("2", "lucy_ws_2"), ("lucy_ws_0", "lucy_ws_0"), ("03", "lucy_ws_3")])
def test_ws_flag_picks_the_instance(value, session):
    assert Lucy.parse_args(["-ws", value]).ws == session


@pytest.mark.parametrize("value", ["robot", "lucy_ws", "lucy_ws_x", "../x"])
def test_ws_flag_rejects_names_without_a_number(value):
    with pytest.raises(SystemExit):
        Lucy.parse_args(["-ws", value])


def test_ws_flag_is_optional():
    assert Lucy.parse_args([]).ws is None


@pytest.mark.parametrize("platform, missing, ok", [
    ("linux", None, True), ("linux", "git", False), ("linux", "pixi", False), ("linux", "tmux", False),
    ("win32", "git", False), ("win32", "tmux", True),
])
def test_lucy_stops_when_a_prerequisite_is_missing(monkeypatch, capsys, platform, missing, ok):
    def ensure_pixi():
        if missing == "pixi":
            Lucy.install.fail("pixi", "pixi is not installed")
    monkeypatch.setattr(Lucy.sys, "platform", platform)
    monkeypatch.setattr(Lucy.install, "command_ok", lambda cmd: cmd[0] != missing)
    monkeypatch.setattr(Lucy.install, "ensure_pixi", ensure_pixi)
    monkeypatch.setattr(Lucy.install, "ensure_tmux", lambda: None)
    assert Lucy.check_prereqs() is ok
    assert ok or missing in capsys.readouterr().err
