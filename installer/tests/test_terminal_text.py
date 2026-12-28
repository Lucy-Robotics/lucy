import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from terminal_text import clock_text, display_width, fit  # noqa: E402


def test_fit_counts_what_tabs_and_wide_characters_take():
    assert fit("a\tb", 20) == "a   b"
    assert display_width(fit("🔍 Resolving packages... " * 5, 30)) <= 30
    assert display_width(fit("漢字" * 40, 31)) <= 31
    assert fit("short", 20) == "short"
    assert "\x1b" not in fit("a\x1bb\x07c", 20)


def test_clock_text_shows_the_minutes_left_after_the_hours():
    assert clock_text(59.9) == "59s"
    assert clock_text(60) == "01:00"
    assert clock_text(3599) == "59:59"
    assert clock_text(3600) == "1:00:00"
    assert clock_text(7325) == "2:02:05"
