"""The Lucys of this computer. The `lucy` command starts the last one installed, and all share what is in the home folder."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from place import ROOT, lucy_bin_dir

STARTS = re.compile(r"""exec '(.+)/lucy'|"([^"\n]+)[/\\]installer[/\\]lucy_cli\.py\"""")


def home_folder(variable: str, default: str) -> Path:
    chosen = Path(os.environ.get(variable) or "")
    return chosen if chosen.is_absolute() else Path.home() / default


def state_folder() -> Path:
    return home_folder("XDG_STATE_HOME", ".local/state") / "lucy"


def lucy_command() -> Path:
    return lucy_bin_dir() / ("lucy.cmd" if sys.platform == "win32" else "lucy")


def started_by_command() -> Path | None:
    """The folder of the Lucy that the command starts, None when it is the command of another program."""
    try:
        found = STARTS.search(lucy_command().read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None
    return Path((found[1] or found[2]).replace("'\\''", "'")).resolve() if found else None


def clones_file() -> Path:
    return state_folder() / "clones"


def known() -> list[Path]:
    """The one of the command comes last. It can be older than the list."""
    file = clones_file()
    listed = [Path(line) for line in file.read_text(encoding="utf-8").splitlines()] if file.is_file() else []
    current = started_by_command()
    return [folder for folder in listed if folder != current] + ([current] if current else [])


def remember(root: Path) -> None:
    """Called before the command starts `root`, which hides the Lucy it started."""
    folders = [folder for folder in known() if folder != root] + [root]
    state_folder().mkdir(parents=True, exist_ok=True)
    clones_file().write_text("".join(f"{folder}\n" for folder in folders), encoding="utf-8")


def another_lucy() -> Path | None:
    others = [folder for folder in known() if folder != ROOT and (folder / "installer" / "lucy_cli.py").is_file()]
    return others[-1] if others else None


def start_instead(other: Path) -> None:
    """The command that starts this Lucy starts the other one."""
    if sys.platform == "win32":
        text = lucy_command().read_text(encoding="utf-8")
        text = text.replace(STARTS.search(text)[2], str(other))
    else:  # As install.sh: that script finds the Python of a Lucy on packages and of a compiled one.
        text = "#!/bin/sh\nexec '{}' \"$@\"\n".format(str(other / "lucy").replace("'", "'\\''"))
    with lucy_command().open("w", encoding="utf-8", newline="") as command:
        command.write(text)
