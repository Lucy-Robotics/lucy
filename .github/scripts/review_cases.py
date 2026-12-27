#!/usr/bin/env python3
"""List what the reviews of the merged pull requests teach: review_cases.py > cases.json."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from claude_review_post import TITLE
from github_api import api, pages

DAYS = 14
CLAUDE = "github-actions[bot]"
CODERABBIT = "coderabbitai[bot]"
TEAM = {"OWNER", "MEMBER", "COLLABORATOR"}


def trusted(comment: dict) -> bool:
    """Anyone can comment on a public repository, and these texts reach the agent that writes the prompt."""
    return comment["user"]["login"] in (CLAUDE, CODERABBIT) or comment["author_association"] in TEAM


def case(pull: dict, reviews: list[dict], comments: list[dict]) -> dict | None:
    """None when Claude did not review the pull request, or when nobody else said anything about it."""
    reviewed = [
        {"commit": review["commit_id"], "body": review["body"]} for review in reviews
        if review["user"]["login"] == CLAUDE and (review["body"] or "").startswith(TITLE)
    ]
    comments = [comment for comment in comments if trusted(comment)]
    remarks = [
        {
            "by_claude": comment["user"]["login"] == CLAUDE,
            "author": comment["user"]["login"],
            "commit": comment["original_commit_id"],
            "path": comment["path"],
            "line": comment["original_line"],
            "body": comment["body"],
            "votes": {vote: comment["reactions"][vote] for vote in ("+1", "-1")},
            "replies": [reply["body"] for reply in comments if reply.get("in_reply_to_id") == comment["id"]],
        }
        for comment in comments if not comment.get("in_reply_to_id")
    ]
    if not reviewed or not any(not r["by_claude"] or r["replies"] or any(r["votes"].values()) for r in remarks):
        return None
    return {
        "number": pull["number"], "title": pull["title"], "head": pull["head"]["sha"],
        "claude_reviews": reviewed, "remarks": remarks,
    }


def main() -> None:
    since = (datetime.now(timezone.utc) - timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    comments = defaultdict(list)
    for comment in pages(f"pulls/comments?since={since}"):
        comments[comment["pull_request_url"].rsplit("/", 1)[1]].append(comment)
    cases = []
    for number, said in comments.items():
        pull = api(f"pulls/{number}")
        if pull["merged_at"] and pull["base"]["ref"] == "dev":
            cases.append(case(pull, pages(f"pulls/{number}/reviews"), said))
    print(json.dumps([found for found in cases if found], indent=1))


if __name__ == "__main__":
    main()
