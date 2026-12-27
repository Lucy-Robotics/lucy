#!/usr/bin/env python3
"""Post Claude's remarks as one review of the pull request, each on its line of the diff."""

from __future__ import annotations

import json
import os
import re
import subprocess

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


def api(path: str, *options: str, payload: dict | None = None) -> list | dict:
    command = ["gh", "api", *options, f"repos/{os.environ['GITHUB_REPOSITORY']}/pulls/{os.environ['PR_NUMBER']}/{path}"]
    data = json.dumps(payload) if payload else None
    return json.loads(subprocess.run(command, check=True, capture_output=True, text=True, input=data).stdout)


def pages(path: str) -> list:
    return [item for page in api(f"{path}?per_page=100", "--paginate", "--slurp") for item in page]


def main() -> None:
    first = not any((done["body"] or "").startswith(TITLE) for done in pages("reviews"))
    result = review(json.loads(os.environ["RESULT"])["remarks"], pages("files"), first)
    if result:
        api("reviews", "--input", "-", payload={**result, "event": "COMMENT", "commit_id": os.environ["HEAD_SHA"]})


if __name__ == "__main__":
    main()
