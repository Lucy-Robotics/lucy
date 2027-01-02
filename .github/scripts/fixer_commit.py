#!/usr/bin/env python3
"""Commit a patch on the checked out commit and move the branch to it: fixer_commit.py <patch> <branch> <subject> [--new].

GitHub signs a commit made through its API with the token of an app, and dev refuses unsigned commits.
Prints the subject of the commit.
"""

from __future__ import annotations

import base64
import re
import subprocess
import sys
from urllib.parse import quote

from github_api import api

FIXER = "lucy-fixer[bot]"
SIGN_OFF = f"Signed-off-by: {FIXER} <{FIXER}@users.noreply.github.com>"
SUBJECT = re.compile(r"(feat|evol|fix|docs|test|chore)\([^)]+\): [^\x00-\x1f]+")
OTHER_SUBJECT = "fix(ci): repair the failing checks"


def git(*arguments: str) -> bytes:
    return subprocess.run(["git", *arguments], check=True, capture_output=True).stdout


def send(path: str, payload: dict, method: str = "POST") -> dict:
    return api(path, "-X", method, "--input", "-", payload=payload)


def staged(against: str = "HEAD") -> list[dict]:
    """The staged files as entries of a tree, a deleted one without content."""
    fields = git("diff", "--cached", "--raw", "--no-renames", "--no-abbrev", "-z", against).decode().split("\0")
    entries = []
    for change, path in zip(fields[::2], fields[1::2]):
        old_mode, mode, _, blob, status = change.lstrip(":").split()
        deleted = status == "D"
        entries.append({
            "path": path, "type": "blob", "mode": old_mode if deleted else mode, "sha": None if deleted else blob,
        })
    return entries


def create(message: str, base_tree: str, entries: list[dict], parents: list[str]) -> str:
    tree = send("git/trees", {"base_tree": base_tree, "tree": entries})["sha"]
    return send("git/commits", {"message": f"{message}\n\n{SIGN_OFF}", "tree": tree, "parents": parents})["sha"]


def upload(entries: list[dict]) -> None:
    for entry in filter(lambda entry: entry["sha"], entries):
        content = base64.b64encode(git("cat-file", "blob", entry["sha"])).decode()
        send("git/blobs", {"content": content, "encoding": "base64"})


def fast_forward(branch: str, sha: str) -> None:
    send(f"git/refs/heads/{quote(branch)}", {"sha": sha, "force": False}, "PATCH")


def commit(branch: str, subject: str, new: bool) -> None:
    entries = staged()
    if not entries or any(entry["path"].startswith(".github/") for entry in entries):
        sys.exit("::error::the fix is empty or edits .github, refused")
    upload(entries)
    head, base_tree = git("rev-parse", "HEAD", "HEAD^{tree}").decode().split()
    made = create(subject, base_tree, entries, [head])
    if new:
        send("git/refs", {"ref": f"refs/heads/{branch}", "sha": made})
    else:
        fast_forward(branch, made)


def main() -> None:
    patch, branch, subject, *new = sys.argv[1:]
    git("apply", "--index", patch)
    subject = subject if SUBJECT.fullmatch(subject) else OTHER_SUBJECT
    commit(branch, subject, new == ["--new"])
    print(subject)


if __name__ == "__main__":
    main()
