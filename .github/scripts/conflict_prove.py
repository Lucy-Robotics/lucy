#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

from conflict_merge import LOCK_COMMANDS, Merge, Unsolved, apply, check, merge
from fixer_commit import git
from fixer_prove import Unproved, passes

COPY = "/home/tester/lucy"


def as_tester(command: str) -> str:
    return f"sudo -H -u tester bash -c {shlex.quote(f'cd {COPY} && {command}')}"


def copy_for_the_tester() -> None:
    subprocess.run(["sudo", "cp", "-r", ".", COPY], check=True)
    subprocess.run(["sudo", "chown", "-R", "tester:", COPY], check=True)


def regenerate(path: str) -> None:
    folder = Path(path).parent
    if not passes(as_tester(f"cd {shlex.quote(str(folder))} && {LOCK_COMMANDS[Path(path).name]}")):
        raise Unsolved(f"`{path}` cannot be generated again.")


def take_back(path: str) -> None:
    content = subprocess.run(["bash", "-c", as_tester(f"cat {shlex.quote(path)}")], check=True, capture_output=True).stdout
    blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], input=content, check=True, capture_output=True).stdout
    git("update-index", "--cacheinfo", f"100644,{blob.decode().strip()},{path}")


def prove(merged: Merge, patch: str, result: dict) -> None:
    if not result["solved"]:
        raise Unsolved(result["reason"])
    if merged.texts and not result["checks"]:
        raise Unsolved("no test covers it.")
    apply(merged, patch)
    if merged.locks:
        git("checkout", "-q", merged.base, "--", *merged.locks)
    copy_for_the_tester()
    for path in merged.locks:
        regenerate(path)
        take_back(path)
    check(merged)
    for command in result["checks"]:
        if not passes(as_tester(command)):
            raise Unsolved(f"`{command}` fails on the merge.")


def main() -> None:
    patch, proved = sys.argv[1:]
    merged = merge(os.environ["HEAD"], os.environ["BASE"])
    result = json.loads(os.environ["RESULT"])
    problem = ""
    try:
        prove(merged, patch, result)
        Path(proved).write_bytes(git("diff", "--cached", "--binary", "--no-renames", merged.tree))
    except (Unsolved, Unproved) as unsolved:
        problem = str(unsolved)
    print(f"{problem or 'proved'}\n{result['reason']}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"problem={json.dumps(problem)}\nproved={json.dumps(not problem)}\n")


if __name__ == "__main__":
    main()
