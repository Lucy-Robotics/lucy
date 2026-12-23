import re

import pytest

from launcher import domain_field, links, row_bar, sections, tui
from launcher.domain_field import DOMAIN_ROW
from launcher.links import LinkRow
from launcher.sections import SectionRow

WIDTH = 120


class _Curses:
    A_BOLD, A_DIM, A_NORMAL, A_REVERSE, A_COLOR = 1, 2, 0, 4, 0xFF00
    A_ITALIC = 1 << 31
    COLOR_YELLOW, COLOR_RED, COLOR_CYAN, COLOR_GREEN = 3, 1, 6, 2
    error = Exception

    def __init__(self, colors):
        self.COLORS = colors
        self.pairs = {}

    def has_colors(self):
        return True

    def init_pair(self, n, fg, bg):
        self.pairs[n] = (fg, bg)

    def color_pair(self, n):
        return n << 8

    def pair_number(self, attr):
        if attr >= 1 << 31:
            raise OverflowError("Python int too large to convert to C int")
        return (attr & self.A_COLOR) >> 8


class _Screen:
    def __init__(self):
        self.writes = []

    def getmaxyx(self):
        return (80, WIDTH)

    def erase(self):
        self.writes = []

    def refresh(self):
        pass

    def addstr(self, y, x, text, attr=0):
        self.writes.append((y, x, text, attr))


def _setup(monkeypatch, colors):
    fake = _Curses(colors)
    for module in (tui, domain_field, links, sections, row_bar):
        monkeypatch.setattr(module, "curses", fake)
    monkeypatch.setattr(row_bar, "_mode", None)
    monkeypatch.setattr(
        tui, "get_pkg_status", lambda p: "running" if p.id == "rqt" else "stopped"
    )
    return fake


def _draw(state, pick):
    screen = _Screen()
    shown = tui.draw_tui(screen, state, 0, None, None)
    current = next(i for i, item in enumerate(shown) if pick(item))
    screen.erase()
    tui.draw_tui(screen, state, current, None, None)
    y = next(y for y, _, t, _ in screen.writes if t.startswith("> "))
    return screen.writes, y


def _pair(attr):
    return (attr & 0xFF00) >> 8


PICKS = {
    "package": lambda item: getattr(item, "id", None) == "rqt",
    "link": lambda item: isinstance(item, LinkRow),
    "domain": lambda item: item is DOMAIN_ROW,
    "header": lambda item: isinstance(item, SectionRow) and item.title == "Tools",
}


FIRST = {"package": "rqt GUI", "link": "\u2197", "domain": "ROS", "header": "Tools"}


@pytest.mark.parametrize("kind", PICKS)
def test_only_the_text_after_the_prefix_and_box_sits_on_grey(
    isolated_state, monkeypatch, kind
):
    fake = _setup(monkeypatch, 256)
    tui.init_colors()
    writes, y = _draw(isolated_state, PICKS[kind])
    row = [w for w in writes if w[0] == y]
    lead = [w for w in row if _pair(w[3]) < row_bar.SHIFT]
    barred = [w for w in row if _pair(w[3]) >= row_bar.SHIFT]
    assert all(re.fullmatch(r"[> ]*(\[[ x]\] )?", t) for _, _, t, _ in lead)
    assert max(x for _, x, _, _ in lead) < min(x for _, x, _, _ in barred)
    assert barred[0][2].startswith(FIRST[kind])
    assert {fake.pairs[_pair(a)][1] for _, _, _, a in barred} == {row_bar.GREY}
    assert all(len(t) < WIDTH for _, _, t, _ in row)


def test_running_keeps_its_green_on_the_bar(isolated_state, monkeypatch):
    fake = _setup(monkeypatch, 256)
    tui.init_colors()
    writes, y = _draw(isolated_state, PICKS["package"])
    attr = next(a for r, _, t, a in writes if r == y and t == " [RUNNING]")
    assert fake.pairs[_pair(attr)] == (fake.COLOR_GREEN, row_bar.GREY)


def test_other_rows_are_drawn_as_without_the_bar(isolated_state, monkeypatch):
    _setup(monkeypatch, 256)
    plain, y = _draw(isolated_state, PICKS["package"])
    tui.init_colors()
    barred, _ = _draw(isolated_state, PICKS["package"])
    assert [w for w in barred if w[0] != y] == [w for w in plain if w[0] != y]


def test_8_colours_fall_back_to_bold(isolated_state, monkeypatch):
    fake = _setup(monkeypatch, 8)
    tui.init_colors()
    writes, y = _draw(isolated_state, PICKS["package"])
    lead, *text = [w for w in writes if w[0] == y]
    assert lead[2] == "> [ ] " and not lead[3] & fake.A_BOLD
    assert all(a & fake.A_BOLD and _pair(a) < row_bar.SHIFT for _, _, _, a in text)
    assert any(t == " [RUNNING]" and _pair(a) == 4 for _, _, t, a in text)
    assert set(fake.pairs) == {1, 2, 3, 4}
