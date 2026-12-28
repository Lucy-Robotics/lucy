#!/usr/bin/env python3
"""Hook on the answer of the Fixer: refuse it once when its change adds comments to the code.

A Stop hook runs too late: the answer is already given.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

COMMENT = re.compile(r"""^(//+|\{?/\*+|\*+|#)\s+\w|^("{3}|'{3})\w|\s(//|#)\s+\w""")
NEEDED = re.compile(r"Copyright|SPDX|noqa|type: ignore|eslint-|@ts-|shellcheck|clippy", re.IGNORECASE)
CODE = re.compile(r"\.(py|tsx?|jsx?|mjs|css|rs|cpp|hpp|c|h|ino|cs|sh|ps1|ya?ml|toml)$")


def added_comments(diff: str) -> list[str]:
    """A comment that only moved is not an added one."""
    removed = {line[1:].strip() for line in diff.splitlines() if line.startswith("-")}
    found, path = [], ""
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[4:].removeprefix("b/")
        elif line.startswith("+") and CODE.search(path):
            text = line[1:].strip()
            if COMMENT.search(text) and not NEEDED.search(text) and text not in removed:
                found.append(f"{path}: {text}")
    return found


def git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], check=True, capture_output=True, text=True).stdout


def main() -> None:
    told = Path(git("rev-parse", "--git-path", "comments-told").strip())
    git("add", "--intent-to-add", ".")
    found = added_comments(git("diff", "-U0", "HEAD"))
    if found and not told.exists():
        told.touch()
        print("Your change adds comments. Remove them, and put what they say in names or in `reason`:", *found, sep="\n", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
