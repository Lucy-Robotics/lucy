#!/usr/bin/env python3
"""Decide whether the Fixer works on a pull request, and on which remarks: those of the Reviewer in $REMARKS,
those of the CodeRabbit review $REVIEW_ID, or the jobs that failed in this run."""

from __future__ import annotations

import json
import os
import re
from itertools import takewhile

from fixer_commit import FIXER
from github_api import api, graphql, pages

MAX_TRIES = 3
SUMMARY_JOB = "ci-ok"
DEV_RUNS = "actions/workflows/{}/runs?branch=dev&event=push&status=completed&per_page=1"
TAGS = "details|summary|picture|source|img|br|dl|dt|dd|sub|sup"
NOISE = re.compile(rf"<!--.*?-->|<details>.*?</details>|</?(?:{TAGS})\b[^>]*>", re.DOTALL)
THREADS = """query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name){pullRequest(number:$number){
reviewThreads(last:100){nodes{id isResolved path line originalLine
comments(first:1){nodes{body pullRequestReview{databaseId}}}}}}}}"""


def tries_in_a_row(authors: list[str]) -> int:
    return len(list(takewhile(lambda name: name == FIXER, reversed(authors))))


def is_candidate(pull: dict, allowed: set[str]) -> bool:
    return pull["state"] == "open" and not pull["draft"] and pull["user"]["login"] in {*allowed, FIXER}


def ci_remarks(failed: set[str], failed_on_dev: set[str]) -> list[dict]:
    """Nothing when a job was only cancelled, or when dev fails the same jobs."""
    if failed <= failed_on_dev:
        return []
    text = f"These CI jobs failed: {', '.join(sorted(failed))}. Their logs are in `ci-failure.log`."
    return [{"kind": "ci", "path": "", "line": 0, "text": text}]


def coderabbit_remarks(threads: list[dict], review: int) -> list[dict]:
    remarks = []
    for thread in threads:
        comment = thread["comments"]["nodes"][0]
        if thread["isResolved"] or (comment["pullRequestReview"] or {}).get("databaseId") != review:
            continue
        remarks.append({
            "kind": "bug" if "potential_issue" in comment["body"] else "cleanup",
            "path": thread["path"], "line": thread["line"] or thread["originalLine"] or 0,
            "text": NOISE.sub("", comment["body"]).strip(), "thread": thread["id"],
        })
    return remarks


def outcome(remarks: list[dict], tries: int) -> dict[str, str]:
    if remarks and tries < MAX_TRIES:
        return {"run": "true", "remarks": json.dumps(remarks)}
    serious = [remark for remark in remarks if remark["kind"] in ("bug", "ci")]
    if serious:
        said = "; ".join(f"{remark['path']} {remark['text']}".strip().replace("\n", " ") for remark in serious)
        return {"ask": f"The Fixer stops after {MAX_TRIES} commits in a row, a person should take over. What is left: {said}"}
    return {}


def failed_jobs(run_id: str) -> set[str]:
    jobs = pages(f"actions/runs/{run_id}/jobs", "jobs")
    return {job["name"] for job in jobs if job["conclusion"] == "failure" and job["name"] != SUMMARY_JOB}


def failed_on_dev() -> set[str]:
    """The jobs that dev fails, under the names they have in the CI of a pull request."""
    failed = set()
    for workflow, prefix in (("ci.yml", ""), ("e2e.yml", "E2E minimal / ")):
        for run in api(DEV_RUNS.format(workflow))["workflow_runs"]:
            failed |= {prefix + name.replace("Workspace (", "Minimal (") for name in failed_jobs(run["id"])}
    return failed


def find_remarks(number: str) -> list[dict]:
    if os.environ["REMARKS"]:
        return json.loads(os.environ["REMARKS"])
    if os.environ["REVIEW_ID"]:
        owner, name = os.environ["GITHUB_REPOSITORY"].split("/")
        pull = graphql(THREADS, owner=owner, name=name, number=int(number))["repository"]["pullRequest"]
        return coderabbit_remarks(pull["reviewThreads"]["nodes"], int(os.environ["REVIEW_ID"]))
    return ci_remarks(failed_jobs(os.environ["GITHUB_RUN_ID"]), failed_on_dev())


def main() -> None:
    number = os.environ["PR_NUMBER"]
    pull = api(f"pulls/{number}")
    # CodeRabbit can answer while the Fixer pushes: its remarks are then checked on the newer commit.
    outdated = not os.environ["REVIEW_ID"] and pull["head"]["sha"] != os.environ["HEAD_SHA"]
    if outdated or not is_candidate(pull, {login.strip() for login in os.environ["AUTHORS"].split(",")}):
        print(f"::notice::the Fixer does not work on pull request {number}")
        return
    authors = [commit["commit"]["author"]["name"] for commit in pages(f"pulls/{number}/commits")]
    found = outcome(find_remarks(number), tries_in_a_row(authors))
    print(f"::notice::{found or 'nothing to fix'}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.writelines(f"{name}={value}\n" for name, value in {**found, "sha": pull["head"]["sha"]}.items())


if __name__ == "__main__":
    main()
