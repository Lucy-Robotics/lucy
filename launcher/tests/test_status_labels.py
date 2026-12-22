import pytest

from launcher import domain_field, links, sections, tui


class _Curses:
    A_BOLD, A_DIM, A_NORMAL, A_REVERSE = 1, 2, 0, 4
    error = Exception

    def color_pair(self, n):
        return n << 8


class _Screen:
    def __init__(self):
        self.writes = []

    def getmaxyx(self):
        return (80, 120)

    def erase(self):
        self.writes = []

    def refresh(self):
        pass

    def addstr(self, y, x, text, attr=0):
        self.writes.append((y, x, text, attr))


@pytest.fixture
def state(isolated_state, monkeypatch):
    for module in (tui, domain_field, links, sections):
        monkeypatch.setattr(module, "curses", _Curses())
    return isolated_state


def _statuses(monkeypatch, **by_id):
    monkeypatch.setattr(tui, "get_pkg_status", lambda p: by_id.get(p.id, "stopped"))


def _row(state, pkg_id, current=0):
    screen = _Screen()
    tui.draw_tui(screen, state, current, None, None)
    name = state.get_by_id(pkg_id).name
    y = next(y for y, _, t, _ in screen.writes if name in t)
    return [(t, a) for r, _, t, a in screen.writes if r == y]


def _text(pieces):
    return "".join(t for t, _ in pieces)


def test_a_stopped_non_core_row_ends_right_after_its_name(state, monkeypatch):
    _statuses(monkeypatch)
    assert _text(_row(state, "rqt")).endswith("rqt GUI")


def test_the_chosen_backend_shows_cores_status(state, monkeypatch):
    _statuses(monkeypatch, core="crashed")
    state.toggle("emulator")
    state.get_by_id("emulator").is_running = True
    assert _text(_row(state, "emulator")) == "  [x] Emulator [CRASHED]"


def test_with_core_off_no_backend_is_ticked(state, monkeypatch):
    _statuses(monkeypatch)
    assert _text(_row(state, "emulator")).startswith("  [ ] Emulator")


def test_a_running_non_core_row_still_shows_running(state, monkeypatch):
    _statuses(monkeypatch, rqt="running")
    assert _text(_row(state, "rqt")).startswith("  [ ] rqt GUI [RUNNING]")


def test_a_crashed_non_core_row_still_shows_crashed(state, monkeypatch):
    _statuses(monkeypatch, rqt="crashed")
    assert _text(_row(state, "rqt")) == "  [ ] rqt GUI [CRASHED]"


def test_a_backend_core_is_not_running_on_shows_no_status(state, monkeypatch):
    _statuses(monkeypatch, core="running", hardware="running")
    state.toggle("emulator")
    state.get_by_id("hardware").is_running = True
    assert _text(_row(state, "emulator")) == "  [x] Emulator"
    assert _text(_row(state, "hardware")) == "  [ ] Hardware [RUNNING]"


def test_the_stopped_backend_shows_stopping_until_core_is_down(state, monkeypatch):
    _statuses(monkeypatch, core="stopping")
    state.toggle("emulator")
    state.toggle("emulator")
    assert not state.get_by_id("core").selected
    assert _text(_row(state, "emulator")) == "  [ ] Emulator [STOPPING]"
    assert _text(_row(state, "hardware")) == "  [ ] Hardware"
