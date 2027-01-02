import io
import sys

from lanes import Lanes
from progress import Progress
from terminal_text import ANSI_RE


class Screen(io.StringIO):
    encoding = "utf-8"


def make(tmp_path=None, planned=()):
    screen = Screen()
    log_path = tmp_path / "install.log" if tmp_path else None
    return Lanes(Progress(planned, stream=screen, log_path=log_path, columns=lambda: (100, 30))), screen


def last_frame(screen) -> list[str]:
    """What the terminal shows after the last redraw (the text after the last erase)."""
    text = screen.getvalue().replace("\x1b[?25l", "").replace("\x1b[?25h", "")
    frame = text.rsplit("\x1b[J", 1)[-1]
    return ANSI_RE.sub("", frame).splitlines()


def py(code: str) -> list[str]:
    return [sys.executable, "-c", code]
