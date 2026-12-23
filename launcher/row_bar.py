import re

try:
    import curses
except ImportError:
    curses = None

GREY = 236
TEXT = 252
SHIFT = 8
_mode = None


def init_row_bar(foregrounds):
    global _mode
    _mode = "bold"
    if curses.has_colors() and curses.COLORS >= 256:
        for pair, fg in enumerate(foregrounds):
            curses.init_pair(SHIFT + pair, fg if fg >= 0 else TEXT, GREY)
        _mode = "grey"


def row_attr(attr):
    if _mode == "grey":
        pair = SHIFT + curses.pair_number(attr & curses.A_COLOR)
        return attr & ~curses.A_COLOR | curses.color_pair(pair)
    return attr | curses.A_BOLD


LEAD = re.compile(r"[> ]*(?:\[[ x]\] )?")


class _Lit:
    def __init__(self, screen):
        self._screen = screen
        self._started = False

    def addstr(self, y, x, text, attr=0):
        lead = 0 if self._started else LEAD.match(text).end()
        if lead:
            self._screen.addstr(y, x, text[:lead], attr)
        if lead < len(text):
            self._screen.addstr(y, x + lead, text[lead:], row_attr(attr))
            self._started = True

    def __getattr__(self, name):
        return getattr(self._screen, name)


def lit_row(screen):
    return screen if _mode is None else _Lit(screen)
