#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import sys

from conflict_gate import ask, listed, say
from conflict_merge import Merge, Unsolved, apply, check, merge
from fixer_commit import create, fast_forward, git, staged, upload
from github_api import api


def push(merged: Merge, patch: str, branch: str, base_ref: str) -> str:
    apply(merged, patch)
    check(merged)
    entries, changed_in_branch = staged(merged.base), staged(merged.head)
    upload([entry for entry in entries if entry in changed_in_branch])
    base_tree = git("rev-parse", f"{merged.base}^{{tree}}").decode().strip()
    made = create(f"Merge branch '{base_ref}' into {branch}", base_tree, entries, [merged.head, merged.base])
    fast_forward(branch, made)
    return made


def main() -> None:
    number, base_ref = int(os.environ["NUMBER"]), os.environ["BASE_REF"]
    pull = api(f"pulls/{number}")
    if pull["state"] != "open" or pull["head"]["sha"] != os.environ["HEAD"]:
        print("::notice::the pull request changed meanwhile, it is left to its author")
        return
    merged = merge(os.environ["HEAD"], os.environ["BASE"])
    try:
        if os.environ["PROVED"] != "true":
            raise Unsolved(json.loads(os.environ["PROBLEM"] or '"the run stopped before the end."'))
        made = push(merged, sys.argv[1], os.environ["BRANCH"], base_ref)
    except Unsolved as unsolved:
        ask(number, merged, base_ref, str(unsolved))
    except subprocess.CalledProcessError as refused:
        print(refused.stdout, refused.stderr)
        ask(number, merged, base_ref, "my merge could not be pushed, the run says why.")
    else:
        reason = json.loads(os.environ["RESULT"])["reason"]
        say(number, made, f"I merged `{base_ref}` and solved the conflict in {listed(merged.files)}: {reason}")


if __name__ == "__main__":
    main()
