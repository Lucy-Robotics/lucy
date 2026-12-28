from __future__ import annotations

import re
import sys
import unicodedata

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")


def enable_ansi() -> bool:
    """Turn on ANSI escape sequences in the Windows console; True when they work."""
    if sys.platform != "win32":
        return True
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_ulong()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))  # VIRTUAL_TERMINAL_PROCESSING
    except Exception:
        return False


def char_width(char: str) -> int:
    """Terminal columns taken by one character: 0 for combining marks, 2 for wide ones and emoji."""
    if unicodedata.category(char) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") or ord(char) >= 0x1F000 else 1


def fit(text: str, room: int, cut: str = "…") -> str:
    """`text` as one printable line of at most `room` columns.

    Tabs become spaces and other control characters are dropped, then wide characters are
    counted for what they take. A line that wrapped would make the display one line taller
    than it counts, and the next redraw would leave its top line behind."""
    text = "".join(c if c >= " " and c != "\x7f" else " " if c == "\t" else "" for c in text.expandtabs(4))
    width = sum(char_width(c) for c in text)
    if width <= room:
        return text
    kept, used = [], 0
    for char in text:
        step = char_width(char)
        if used + step > room - 1:
            break
        kept.append(char)
        used += step
    return "".join(kept) + cut


def display_width(text: str) -> int:
    return sum(char_width(c) for c in text)


def clock_text(seconds: float) -> str:
    seconds = int(seconds)
    if seconds >= 3600:
        return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"
    return f"{seconds // 60:02d}:{seconds % 60:02d}" if seconds >= 60 else f"{seconds}s"
