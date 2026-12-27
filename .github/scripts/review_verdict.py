#!/usr/bin/env python3
"""Compare the trials of two review prompts, in a folder of <prompt>-<case>-<try>.json files.

review_verdict.py sheet <folder> <cases.json>  prints the reviews to judge, without the prompt they come from
review_verdict.py decide <folder>              reads the judgement in $RESULT, writes the outputs better and table
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

KINDS = ("bug", "duplication", "architecture", "comment")


def anonymous(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()[:8]


def sheet(trials: dict[str, list], cases: list[dict]) -> list[dict]:
    rows = [{"id": anonymous(name), **cases[int(name.split("-")[1])], "remarks": found} for name, found in trials.items()]
    return sorted(rows, key=lambda row: row["id"])


def totals(trials: dict[str, list], judged: list[dict]) -> dict[str, Counter]:
    marks = {row["id"]: row for row in judged}
    total = {"old": Counter(), "new": Counter()}
    for name, remarks in trials.items():
        prompt = total[name.split("-")[0]]
        prompt.update({mark: marks[anonymous(name)][mark] for mark in ("found", "others", "false_alarms")})
        prompt.update(remark["kind"] for remark in remarks)
    return total


def is_better(total: dict[str, Counter]) -> bool:
    """More of the missed problems, without losing as many others, a whole kind of remark, or crying wolf more."""
    old, new = total["old"], total["new"]
    return (
        new["found"] > old["found"]
        and new["found"] + new["others"] >= old["found"] + old["others"]
        and new["false_alarms"] <= old["false_alarms"]
        and all(new[kind] or old[kind] < 2 for kind in KINDS)
    )


def table(total: dict[str, Counter], trials: int) -> str:
    columns = {"Missed problems found": "found", "Other real problems": "others", "False alarms": "false_alarms"}
    columns |= {f"Remarks: {kind}": kind for kind in KINDS}
    rows = [" | ".join([prompt, *(str(total[prompt][mark]) for mark in columns.values())]) for prompt in ("old", "new")]
    lines = [" | ".join(["Prompt", *columns]), "|".join(["---"] * (len(columns) + 1)), *rows]
    return "\n".join([f"{trials} reviews of past pull requests with each prompt:", "", *(f"| {line} |" for line in lines)])


def main() -> None:
    folder = Path(sys.argv[2])
    trials = {path.stem: json.loads(path.read_text(encoding="utf-8"))["remarks"] for path in sorted(folder.glob("*.json"))}
    if sys.argv[1] == "sheet":
        print(json.dumps(sheet(trials, json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))), indent=1))
        return
    total = totals(trials, json.loads(os.environ["RESULT"])["reviews"])
    summary = table(total, len(trials) // 2)
    print(summary)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"better={str(is_better(total)).lower()}\ntable<<END\n{summary}\nEND\n")


if __name__ == "__main__":
    main()
