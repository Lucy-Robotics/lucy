"""The folders of the user's modules: write one from an example, or handle those other makers share.

Each shared module is a Git repository of its own. lucy_cli.py runs this, then has Lucy use the change.
"""

import argparse
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import new_module
import place
import user_modules

NEXT = {"robot": "Pick it in the robot menu of the Control Panel.", "addon": "It has a button in the Control Panel.",
        "program": "It starts with the robot, and shows in the 3D view."}
GIT = ["pixi", "exec", "--spec", "git", "git"]
WRITTEN_BY_NPM = (":!panel/package-lock.json", ":!panel/node_modules")


def git(folder: Path, *command: str) -> str:
    return subprocess.run([*GIT, *command], cwd=folder, check=True, stdout=subprocess.PIPE, text=True).stdout


def name_in(address: str) -> str:
    """The name of the repository, as a module name: https://github.com/me/My-Arm.git is my_arm."""
    last = re.split(r"[/:\\]", address.rstrip("/\\").removesuffix(".git"))[-1]
    return last.lower().replace("-", "_").replace(".", "_")


def trusts(name: str) -> bool:
    print(f"{name} can move your robot and read your files. Add it only if you trust its author.", flush=True)
    if os.environ.get("LUCY_YES") == "1":
        return True
    if not sys.stdin.isatty():
        print("Run this in a terminal to answer, or set LUCY_YES=1.", file=sys.stderr)
        return False
    return input(f"Add {name}? [y/N] ").strip().lower() in ("y", "yes")


def find(name: str) -> Path | None:
    return next((folder for folder in user_modules.folders() if folder.name == name), None)


def new(kind: str, name: str) -> None:
    taken = user_modules.names_of_lucy() | {folder.name for folder in user_modules.folders()}
    folder = new_module.create(kind, name, place.MODULES, taken)
    print(f"Created {folder}\n{NEXT[kind]}\nTo see it, and each change you save: lucy dev", flush=True)


def add(address: str) -> bool:
    name = name_in(address)
    if not new_module.NAME.fullmatch(name):
        raise ValueError(f"{address} is not the address of a Git repository")
    if find(name) or name in user_modules.names_of_lucy():
        raise ValueError(f"Lucy already has a module named {name}")
    if not trusts(name):
        return False
    place.MODULES.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=place.MODULES, prefix=".") as download:
        cloned = Path(download, name)
        git(place.MODULES, "clone", "--quiet", "--depth", "1", "--", address, str(cloned))
        if not (cloned / "module.toml").is_file():
            raise ValueError(f"{address} is not a module of Lucy: it has no module.toml")
        is_robot = (cloned / "config" / "robot_definition.yaml").is_file()
        folder = place.MODULES / ("robots" if is_robot else "addons") / name
        folder.parent.mkdir(exist_ok=True)
        cloned.rename(folder)
    print(f"Added {folder}", flush=True)
    return True


def update() -> bool:
    updated = True
    for folder in user_modules.folders():
        if not (folder / ".git").exists():
            continue
        try:
            git(folder, "pull", "--quiet", "--ff-only")
            print(f"{folder.name} is up to date")
        except subprocess.CalledProcessError:
            print(f"{folder.name} stays as it was: Git could not update {folder}", file=sys.stderr)
            updated = False
    return updated


def holds_own_work(folder: Path) -> bool:
    if not (folder / ".git").exists():
        return True
    return bool(git(folder, "status", "--porcelain", "--", ".", *WRITTEN_BY_NPM)
                or git(folder, "log", "--oneline", "--branches", "--not", "--remotes"))


def delete_read_only(delete, path: str, error: OSError) -> None:
    """Windows does not delete a read-only file, and Git makes its objects read-only."""
    if os.name != "nt" or not isinstance(error, PermissionError):
        raise error
    os.chmod(path, stat.S_IWRITE)
    delete(path)


def remove(name: str) -> None:
    folder = find(name)
    if not folder:
        raise ValueError(f"no module named {name} in {place.MODULES}")
    if holds_own_work(folder):
        raise ValueError(f"{name} holds work that is only on this computer. To lose it, delete {folder}")
    shutil.rmtree(folder, onexc=delete_read_only)
    print(f"Removed {name}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(prog="lucy", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    new_module.add_arguments(commands.add_parser("new"))
    commands.add_parser("add").add_argument("address")
    commands.add_parser("update")
    commands.add_parser("remove").add_argument("name")
    args = vars(parser.parse_args())
    command = {"new": new, "add": add, "update": update, "remove": remove}[args.pop("command")]
    try:
        return 1 if command(**args) is False else 0
    except ValueError as error:
        print(f"lucy: {error}", file=sys.stderr)
    except subprocess.CalledProcessError:
        print("lucy: Git failed, see above", file=sys.stderr)
    finally:
        user_modules.load()
    return 1


if __name__ == "__main__":
    sys.exit(main())
