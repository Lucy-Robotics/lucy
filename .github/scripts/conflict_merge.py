#!/usr/bin/env python3
from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from fixer_commit import git
from fixer_prove import MOVES_THE_ROBOT

LOCK_COMMANDS = {
    "pixi.lock": "pixi lock",
    "yarn.lock": "pixi run yarn install --mode=update-lockfile",
    "package-lock.json": "pixi run npm install --package-lock-only --ignore-scripts",
    "Cargo.lock": "pixi run cargo metadata --format-version 1 > /dev/null",
}
IN_ONE_FILE = {"CONFLICT (contents)", "CONFLICT (content)", "CONFLICT (add/add)"}


class Unsolved(Exception):
    pass


@dataclass
class Merge:
    head: str
    base: str
    tree: str
    files: list[str]
    kinds: set[str]

    @property
    def locks(self) -> list[str]:
        return sorted((path for path in self.files if is_lock(path)), key=lambda path: path != "pixi.lock")

    @property
    def texts(self) -> list[str]:
        return [path for path in self.files if not is_lock(path)]


def is_lock(path: str) -> bool:
    return Path(path).name in LOCK_COMMANDS


def is_protected(path: str) -> bool:
    harmless = path.endswith(".md") or "/test/" in path or "/tests/" in path
    return path.startswith(".github/") or (path.startswith(MOVES_THE_ROBOT) and not harmless)


def merge(head: str, base: str) -> Merge:
    command = ["git", "merge-tree", "--write-tree", "--name-only", "-z", head, base]
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode not in (0, 1):
        done.check_returncode()
    listed, _, messages = done.stdout.partition("\0\0")
    tree, *files = listed.rstrip("\0").split("\0")
    conflicted = done.returncode == 1
    return Merge(head, base, tree, files if conflicted else [], set(re.findall(r"\0(CONFLICT \([^)]*\))(?=\0)", messages)))


def names(*arguments: str) -> set[str]:
    return set(filter(None, git("diff", "--name-only", "--no-renames", "-z", *arguments).decode().split("\0")))


def check_out(merged: Merge) -> None:
    git("checkout", "-q", "--detach", merged.head)
    git("read-tree", "-u", "--reset", merged.tree)


def apply(merged: Merge, patch: str) -> None:
    check_out(merged)
    if Path(patch).stat().st_size:
        git("apply", "--index", patch)


def check(merged: Merge) -> None:
    changed = names("--cached", merged.tree)
    allowed = {*merged.files, *names(f"{merged.base}...{merged.head}")}
    if outside := sorted(path for path in changed if path not in allowed or is_protected(path)):
        raise Unsolved(f"it needs a change in {', '.join(outside)}, which is not mine to make.")
    if untouched := sorted(set(merged.files) - changed):
        raise Unsolved(f"nothing solves {', '.join(untouched)}.")
    if "leftover conflict marker" in leftovers(merged):
        raise Unsolved("conflict markers are left in the files.")


def leftovers(merged: Merge) -> str:
    command = ["git", "diff", "--cached", "--check", merged.base, "--", *merged.files]
    return subprocess.run(command, capture_output=True, text=True).stdout


def describe(merged: Merge, folder: Path) -> None:
    folder.mkdir()
    start = git("merge-base", merged.head, merged.base).decode().strip()
    for name, side in (("branch", merged.head), ("base", merged.base)):
        (folder / f"{name}.diff").write_bytes(git("diff", start, side, "--", *merged.texts))
        (folder / f"{name}-commits.txt").write_bytes(git("log", "--format=%h %s", f"{start}..{side}", "--", *merged.texts))
    (folder / "tree.txt").write_text(merged.tree)
    (folder / "files.txt").write_text("\n".join(merged.texts) + "\n")


def main() -> None:
    head, base, folder = sys.argv[1:]
    merged = merge(head, base)
    describe(merged, Path(folder))
    check_out(merged)


if __name__ == "__main__":
    main()
