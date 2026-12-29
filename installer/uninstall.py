"""Remove Lucy from this computer: its folder, and what it keeps in the home folder of the user.

`lucy uninstall` calls main(). On Windows, Lucy.exe asks the questions, deletes the folder, and runs:

    uninstall.py plan             what the user has to know before, as JSON
    uninstall.py home [--data]    remove what is outside the folder, and the user's own data
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

import running_lucy
from own_work import work_in_lucy
from place import ROOT, lucy_bin_dir

USB_RULES = Path("/etc/udev/rules.d")
COMMAND = re.compile(r"""exec '(.+)/lucy'|"([^"\n]+)[/\\]installer[/\\]lucy_cli\.py\"""")
SHOWN = 5


def home_folder(variable: str, default: str) -> Path:
    chosen = Path(os.environ.get(variable) or "")
    return (chosen if chosen.is_absolute() else Path.home() / default) / "lucy"


def data_folder() -> Path:
    return home_folder("XDG_DATA_HOME", ".local/share")


def lucy_command() -> Path:
    return lucy_bin_dir() / ("lucy.cmd" if sys.platform == "win32" else "lucy")


def started_by(command: Path) -> Path | None:
    """The folder of the Lucy that this command starts, None for the command of another program."""
    try:
        found = COMMAND.search(command.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None
    return Path((found[1] or found[2]).replace("'\\''", "'")).resolve() if found else None


def another_lucy() -> Path | None:
    folder = started_by(lucy_command())
    return folder if folder and folder != ROOT and (folder / "installer" / "lucy_cli.py").is_file() else None


def outside_folder() -> list[Path]:
    """What Lucy wrote outside its folder and writes again when needed. Another Lucy still uses it."""
    if another_lucy():
        return []
    data = data_folder()
    paths = [home_folder("XDG_STATE_HOME", ".local/state"), home_folder("XDG_CACHE_HOME", ".cache"),
             Path.home() / ".cache" / "lucy",
             data.parent / "bash-completion" / "completions" / "lucy", data.parent / "zsh" / "site-functions" / "_lucy"]
    if started_by(lucy_command()):
        paths.insert(0, lucy_command())
    return [path for path in dict.fromkeys(paths) if os.path.lexists(path)]


def user_data() -> Path | None:
    """The robot configurations, the recordings and the journal."""
    folder = data_folder()
    return folder if not another_lucy() and folder.is_dir() and any(folder.iterdir()) else None


def remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


def remove_outside(with_data: bool) -> None:
    data = user_data()
    for path in outside_folder():
        remove(path)
    if data and with_data:
        remove(data)


def confirms(question: str) -> bool:
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def sizes(paths: list[Path]) -> str:
    return subprocess.run(["du", "-sh", *map(str, paths)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout


def stop_running(stop: Callable[[], int]) -> bool:
    if not running_lucy.answers():
        return True
    if stop() != 0:
        return False
    end = time.monotonic() + 10
    while running_lucy.answers() and time.monotonic() < end:
        time.sleep(0.1)
    return not running_lucy.answers()


def refusal() -> str | None:
    if sys.platform == "win32":
        return "on Windows, use the Uninstall button of Lucy.exe"
    try:
        work = work_in_lucy()
    except (OSError, subprocess.CalledProcessError) as error:
        reason = getattr(error, "stderr", None) or error
        return f"Git could not check {ROOT} for work of yours, nothing was removed. {str(reason).strip()}"
    if work:
        more = [f"and {len(work) - SHOWN} more"] if len(work) > SHOWN else []
        return "\n  ".join([f"{ROOT} holds work that is only on this computer:", *work[:SHOWN], *more]) + \
            "\nPush it or move it, then run lucy uninstall again."
    if not sys.stdin.isatty():
        return "run this in a terminal to answer its questions"
    return None


def main(stop: Callable[[], int]) -> int:
    reason = refusal()
    if reason:
        print(f"lucy: {reason}", file=sys.stderr)
        return 1
    other, data = another_lucy(), user_data()
    print(f"This removes:\n{sizes([ROOT, *outside_folder()])}", end="")
    if other:
        print(f"The lucy command and your settings stay, for the Lucy in {other}.")
    if not confirms("Remove Lucy?"):
        return 1
    with_data = bool(data) and confirms(f"Also remove your robot configurations and recordings, in {data}?")
    if not stop_running(stop):
        print("lucy: Lucy still runs, nothing was removed. Quit it, then run lucy uninstall again.", file=sys.stderr)
        return 1
    try:
        remove_outside(with_data)
        shutil.rmtree(ROOT)
    except OSError as error:
        print(f"lucy: could not remove everything: {error}", file=sys.stderr)
        return 1
    print("Lucy is removed." + (f" Your robot configurations and recordings are in {data}." if data and not with_data else ""))
    if not other and any(USB_RULES.glob("99-lucy-*.rules")):
        print(f"The USB rule needs your password: sudo rm {USB_RULES}/99-lucy-*.rules")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["plan", "home"])
    parser.add_argument("--data", action="store_true")
    arguments = parser.parse_args()
    if arguments.command == "home":
        remove_outside(arguments.data)
    else:
        folder = user_data()
        print(json.dumps({"work": work_in_lucy(), "data": str(folder) if folder else None}))
