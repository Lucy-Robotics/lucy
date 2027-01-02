"""The work in a Git clone that is nowhere else: the files Git does not have, and the commits nobody pushed."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

import local_environment
import user_modules
from place import GIT, ROOT

WRITTEN_BY_NPM = (":!panel/package-lock.json", ":!panel/node_modules")


def own_work(folder: Path, git: Callable[..., str]) -> list[str]:
    files = git(folder, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--", ".", *WRITTEN_BY_NPM)
    # A clone brings tags whose commits are on no branch of GitHub.
    commits = git(folder, "log", "--oneline", "--exclude=refs/tags/*", "--all", "--not", "--remotes")
    return [entry[3:] for entry in files.split("\0") if entry] + commits.splitlines()


def git(folder: Path, *command: str) -> str:
    return subprocess.run([GIT, "-C", str(folder), *command], check=True, capture_output=True,
                          encoding="utf-8", errors="replace").stdout


def work_in_module(folder: Path) -> list[str]:
    name = f"{folder.relative_to(ROOT).as_posix()}/"
    return [f"{name}{inside}" for inside in own_work(folder, git)] if (folder / ".git").exists() else [name]


def work_in_lucy() -> list[str]:
    """What deleting the folder of Lucy would lose for good."""
    if not (ROOT / ".git").exists():
        return [item for folder in user_modules.folders() for item in work_in_module(folder)]
    if git(ROOT, "worktree", "list", "--porcelain").count("worktree ") > 1:
        return ["other Git worktrees, which share its history"]
    by_install = {"pixi.toml", "pixi.lock"} if local_environment.is_only_edit(ROOT) else set()
    work = []
    for item in own_work(ROOT, git):
        if item.endswith("/") and (ROOT / item / ".git").exists():  # A module added by its address.
            work += work_in_module(ROOT / item)
        elif item not in by_install:
            work.append(item)
    return work
