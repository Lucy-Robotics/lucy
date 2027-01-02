#!/usr/bin/env python3
"""Show the Reviewer's remarks in the run and on the lines of the diff, and keep them for its next review."""

from __future__ import annotations

import json
import os
from pathlib import Path

HISTORY = Path("reviews.json")
MAX_REMARKS = 10


def escaped(text: str) -> str:
    """A line break would end the workflow command, and start another one."""
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def annotation(remark: dict) -> str:
    path = escaped(remark["path"]).replace(":", "%3A").replace(",", "%2C")
    return f"::warning file={path},line={remark['line']},title=Reviewer: {remark['kind']}::{escaped(remark['text'])}"


def summary(remarks: list[dict]) -> str:
    if not remarks:
        return "Reviewer: nothing to report."
    rows = [f"- `{r['path']}:{r['line']}` **{r['kind'].capitalize()}**: {r['text']}" for r in remarks]
    return "\n".join([f"Reviewer: {len(remarks)} to look at. The label `no-claude-review` turns it off.", "", *rows])


def main() -> None:
    remarks = json.loads(os.environ["RESULT"])["remarks"][:MAX_REMARKS]
    print("\n".join(map(annotation, remarks)))
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as page:
        page.write(summary(remarks) + "\n")
    if remarks:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"remarks={json.dumps(remarks)}\n")
    earlier = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []
    HISTORY.write_text(json.dumps([*earlier, {"commit": os.environ["HEAD_SHA"], "remarks": remarks}]), encoding="utf-8")


if __name__ == "__main__":
    main()
