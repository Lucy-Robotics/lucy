import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from terminal_text import display_width, fit  # noqa: E402


def test_fit_counts_what_tabs_and_wide_characters_take():
    assert fit("a\tb", 20) == "a   b"
    assert display_width(fit("🔍 Resolving packages... " * 5, 30)) <= 30
    assert display_width(fit("漢字" * 40, 31)) <= 31
    assert fit("short", 20) == "short"
    assert "\x1b" not in fit("a\x1bb\x07c", 20)
