"""Remove Lucy from this computer: its folder, and what it keeps in the home folder of the user.

`lucy uninstall` calls main(). On Windows, Lucy.exe asks the questions, deletes the folder, and runs:

    uninstall.py plan             what the user has to know before, as JSON
    uninstall.py home [--data]    remove what is outside the folder, and the user's own data
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

import running_lucy
import shell_startup
from clones import another_lucy, clones_file, home_folder, lucy_command, start_instead, started_by_command, state_folder
from env_file import load_dotenv
from own_work import work_in_lucy
from place import MODULES, ROOT

sys.path.insert(0, str(MODULES / "core" / "config_generator"))
from lucy_config_generator.data_dir import CACHE_DIR_ENV, DATA_DIR_ENV, lucy_cache_dir, lucy_data_dir  # noqa: E402

USB_RULES = Path("/etc/udev/rules.d")
SHOWN = 5


def written_in(folder: Path, variable: str, *names: str) -> list[Path]:
    """A folder the user chose with this variable can hold other files: only these are of Lucy."""
    return [folder / name for name in names] if os.environ.get(variable, "").strip() else [folder]


def data_folders() -> list[Path]:
    return [*written_in(ROOT / lucy_data_dir(), DATA_DIR_ENV, "robots"), state_folder()]


def cache_folders() -> list[Path]:
    """Without those that share a folder with the data."""
    folders = [*written_in(ROOT / lucy_cache_dir(), CACHE_DIR_ENV, "robots", "custom", "meshes"), Path.home() / ".cache" / "lucy"]
    return [folder for folder in folders
            if not any(folder in (data, *data.parents) or data in folder.parents for data in data_folders())]


def work() -> list[str]:
    """What is lost with the folder of Lucy, the data included when the user chose to have it there."""
    inside = [folder for folder in (ROOT / lucy_data_dir(), state_folder()) if ROOT in folder.resolve().parents and user_files(folder)]
    return work_in_lucy() + [str(folder) for folder in inside]


def outside_folder() -> list[Path]:
    """What Lucy wrote outside its folder and writes again when needed. Another Lucy still uses it."""
    if another_lucy():
        return []
    shared = home_folder("XDG_DATA_HOME", ".local/share")
    written = [path if user_files(path.parent) else path.parent for path in written_beside_user_files()]
    paths = [*written, *cache_folders(), shared / "bash-completion" / "completions" / "lucy", shared / "zsh" / "site-functions" / "_lucy"]
    if started_by_command():
        paths.insert(0, lucy_command())
    return [path for path in dict.fromkeys(paths) if os.path.lexists(path)]


def written_beside_user_files() -> list[Path]:
    return [clones_file(), *shell_startup.completion_scripts()]


def user_files(folder: Path) -> list[Path]:
    return [path for path in folder.iterdir() if path not in written_beside_user_files()] if folder.is_dir() else []


def user_data() -> list[Path]:
    """The robot configurations, the recordings and the journal, then the settings, such as the buttons of the gamepad."""
    if another_lucy():
        return []
    return [folder for folder in dict.fromkeys(data_folders()) if user_files(folder)]


def names(folders: list[Path]) -> str:
    return " and ".join(map(str, folders))


def remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


def remove_outside(with_data: bool) -> None:
    other = another_lucy()
    if other and started_by_command() == ROOT:
        start_instead(other)
    if not other:
        shell_startup.turn_off_completion()
    for path in [*outside_folder(), *(user_data() if with_data else [])]:
        if os.path.lexists(path):  # One can hold the next.
            remove(path)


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
        lost = work()
    except (OSError, subprocess.CalledProcessError) as error:
        reason = getattr(error, "stderr", None) or error
        return f"Git could not check {ROOT} for work of yours, nothing was removed. {str(reason).strip()}"
    if lost:
        more = [f"and {len(lost) - SHOWN} more"] if len(lost) > SHOWN else []
        return "\n  ".join([f"{ROOT} holds work that is only on this computer:", *lost[:SHOWN], *more]) + \
            "\nPush it or move it, then run lucy uninstall again."
    if not sys.stdin.isatty():
        return "run this in a terminal to answer its questions"
    return None


def main(stop: Callable[[], int]) -> int:
    load_dotenv(ROOT)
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
    with_data = bool(data) and confirms(f"Also remove your robot configurations, recordings and settings, in {names(data)}?")
    if not stop_running(stop):
        print("lucy: Lucy still runs, nothing was removed. Quit it, then run lucy uninstall again.", file=sys.stderr)
        return 1
    try:
        remove_outside(with_data)
        shutil.rmtree(ROOT)
    except OSError as error:
        print(f"lucy: could not remove everything: {error}", file=sys.stderr)
        return 1
    print("Lucy is removed." + (f" Your robot configurations, recordings and settings are in {names(data)}." if data and not with_data else ""))
    if not other and any(USB_RULES.glob("99-lucy-*.rules")):
        print(f"The USB rule needs your password: sudo rm {USB_RULES}/99-lucy-*.rules")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["plan", "home"])
    parser.add_argument("--data", action="store_true")
    arguments = parser.parse_args()
    load_dotenv(ROOT)
    if arguments.command == "home":
        remove_outside(arguments.data)
    else:
        print(json.dumps({"work": work(), "data": names(user_data()) or None}))
