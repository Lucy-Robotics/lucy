#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

from conflict_merge import IN_ONE_FILE, Merge, is_protected, merge
from fixer_commit import FIXER, git, send
from fixer_gate import is_candidate
from github_api import pages

MAX_MERGES_A_DAY = 3
OPENING = "This pull request is in conflict with"


def is_wanted(pull: dict, authors: set[str]) -> bool:
    return (
        is_candidate(pull, authors)
        and (pull["head"]["repo"] or {}).get("full_name") == os.environ["GITHUB_REPOSITORY"]
        and pull["base"]["ref"] != "master"
        and not any(pull[side]["ref"].startswith("release/") for side in ("base", "head"))
        and "no-autofix" not in {label["name"] for label in pull["labels"]}
    )


def merges_of_the_day(commits: list[dict]) -> int:
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return sum(
        len(commit["parents"]) == 2 and commit["commit"]["author"]["name"] == FIXER and commit["commit"]["committer"]["date"] > yesterday
        for commit in commits
    )


def obstacle(merged: Merge, merges: int) -> str | None:
    if any(map(is_protected, merged.files)):
        return "a person decides for the code of the robot and of the CI."
    if not merged.kinds <= IN_ONE_FILE:
        return "a file was moved or deleted on one side."
    if merges >= MAX_MERGES_A_DAY:
        return f"I already merged {merges} times here in a day."
    return None


def has_asked(number: int, head: str) -> bool:
    return any(
        review["user"] and review["user"]["login"] == FIXER
        and review["commit_id"] == head and review["body"].startswith(OPENING)
        for review in pages(f"pulls/{number}/reviews")
    )


def say(number: int, commit: str, text: str) -> None:
    send(f"pulls/{number}/reviews", {"event": "COMMENT", "commit_id": commit, "body": " ".join(text.split())})


def ask(number: int, merged: Merge, base_ref: str, reason: str) -> None:
    say(number, merged.head, f"{OPENING} `{base_ref}` in {listed(merged.files)}, and I did not solve it: {reason}")


def listed(files: list[str]) -> str:
    return ", ".join(f"`{path}`" for path in files)


def work(pull: dict) -> dict | None:
    number, branch, base_ref = pull["number"], pull["head"]["ref"], pull["base"]["ref"]
    head, base = (git("rev-parse", f"refs/remotes/origin/{ref}").decode().strip() for ref in (branch, base_ref))
    merged = merge(head, base)
    if not merged.files:
        return None
    if has_asked(number, head):
        print(f"::notice::#{number} already waits for a person")
        return None
    if reason := obstacle(merged, merges_of_the_day(pages(f"pulls/{number}/commits"))):
        ask(number, merged, base_ref, reason)
        print(f"::notice::#{number} is for a person: {reason}")
        return None
    return {"number": number, "branch": branch, "base_ref": base_ref, "head": head, "base": base, "claude": bool(merged.texts)}


def main() -> None:
    authors = {login.strip() for login in os.environ["AUTHORS"].split(",")}
    pulls = [pull for pull in pages("pulls?state=open") if is_wanted(pull, authors)]
    git("fetch", "-q", "origin")
    found = list(filter(None, map(work, pulls)))
    print(f"::notice::{len(pulls)} pull requests read, conflicts to solve: {[pull['number'] for pull in found]}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"pulls={json.dumps(found)}\n")


if __name__ == "__main__":
    main()
