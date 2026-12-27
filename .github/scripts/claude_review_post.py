#!/usr/bin/env python3
"""Post Claude's remarks as one review of the pull request, each on its line of the diff."""

from __future__ import annotations

import json
import os
import re

from github_api import api, pages

TITLE = "Claude review"
MAX_REMARKS = 5
HUNK = re.compile(r"@@ -\S+ \+(\d+)")


def lines_in_diff(patch: str) -> set[int]:
    lines, number = set(), 0
    for row in patch.splitlines():
        if hunk := HUNK.match(row):
            number = int(hunk[1])
        elif not row.startswith(("-", "\\")):
            lines.add(number)
            number += 1
    return lines


def review(remarks: list[dict], files: list[dict], first: bool) -> dict | None:
    """GitHub refuses a whole review when one comment is outside the diff: such a remark goes in the body."""
    remarks = remarks[:MAX_REMARKS]
    if not remarks:
        return {"body": f"{TITLE}: nothing to report.", "comments": []} if first else None
    lines = {file["filename"]: lines_in_diff(file.get("patch", "")) for file in files}
    comments, elsewhere = [], []
    for remark in remarks:
        path, line, text = remark["path"], remark["line"], f"**{remark['kind'].capitalize()}**: {remark['text']}"
        if line in lines.get(path, ()):
            comments.append({"path": path, "line": line, "side": "RIGHT", "body": text})
        else:
            elsewhere.append(f"- `{path}:{line}` {text}")
    body = f"{TITLE}: {len(remarks)} to look at. It blocks nothing, the label `no-claude-review` turns it off."
    return {"body": "\n\n".join([body, *elsewhere]), "comments": comments}


def main() -> None:
    pull = f"pulls/{os.environ['PR_NUMBER']}"
    first = not any((done["body"] or "").startswith(TITLE) for done in pages(f"{pull}/reviews"))
    result = review(json.loads(os.environ["RESULT"])["remarks"], pages(f"{pull}/files"), first)
    if result:
        payload = {**result, "event": "COMMENT", "commit_id": os.environ["HEAD_SHA"]}
        api(f"{pull}/reviews", "--input", "-", payload=payload)


if __name__ == "__main__":
    main()
