"""The work in a Git clone that is nowhere else: the files Git does not have, and the commits nobody pushed."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

import local_environment
from place import GIT, PACKAGES, ROOT

WRITTEN_BY_NPM = (":!panel/package-lock.json", ":!panel/node_modules")


def own_work(folder: Path, git: Callable[..., str], *published: str) -> list[str]:
    """`published` are commits that are on GitHub, though no remote branch of the clone says so."""
    files = git(folder, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--", ".", *WRITTEN_BY_NPM)
    # A clone brings tags whose commits are on no branch of GitHub.
    commits = git(folder, "log", "--oneline", "--exclude=refs/tags/*", "--all", "--not", "--remotes", *published)
    return [entry[3:] for entry in files.split("\0") if entry] + commits.splitlines()


def git(folder: Path, *command: str) -> str:
    return subprocess.run([GIT, "-C", str(folder), *command], check=True, capture_output=True,
                          encoding="utf-8", errors="replace").stdout


def published_commit() -> list[str]:
    """A clone on packages has no remote branch, only the commit its packages were built from."""
    file = PACKAGES / "commit"
    commit = file.read_text(encoding="utf-8").strip() if file.is_file() else ""
    known = commit and subprocess.run([GIT, "-C", str(ROOT), "cat-file", "-e", f"{commit}^{{commit}}"],
                                      stderr=subprocess.DEVNULL).returncode == 0
    return [commit] if known else []


def work_in_lucy() -> list[str]:
    """What deleting the folder of Lucy would lose for good."""
    if not (ROOT / ".git").exists():
        return []
    if git(ROOT, "worktree", "list", "--porcelain").count("worktree ") > 1:
        return ["other Git worktrees, which share its history"]
    by_install = {"pixi.toml", "pixi.lock"} if local_environment.is_only_edit(ROOT) else set()
    work = []
    for item in own_work(ROOT, git, *published_commit()):
        if item.endswith("/") and (ROOT / item / ".git").exists():  # A module added by its address.
            work += [f"{item}{inside}" for inside in own_work(ROOT / item, git)]
        elif item not in by_install:
            work.append(item)
    return work
