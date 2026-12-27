#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
from itertools import takewhile

FIXER = "lucy-ci-fix"
MAX_TRIES = 2
SUMMARY_JOB = "ci-ok"
DEV_RUNS = "actions/workflows/ci.yml/runs?branch=dev&event=push&status=completed&per_page=1"


def tries_in_a_row(authors: list[str]) -> int:
    return len(list(takewhile(lambda name: name == FIXER, reversed(authors))))


def is_candidate(pull: dict, head_sha: str, allowed: set[str]) -> bool:
    return (
        pull["state"] == "open"
        and not pull["draft"]
        and pull["head"]["sha"] == head_sha
        and pull["user"]["login"] in allowed
    )


def stop_reason(commit_authors: list[str], failed: set[str], failed_on_dev: set[str]) -> str | None:
    if tries_in_a_row(commit_authors) >= MAX_TRIES:
        return f"The CI fix agent stops here: CI still fails after {MAX_TRIES} tries. A person should take over."
    if not failed:
        return "The CI fix agent did nothing: no job failed, one was cancelled or timed out. Run it again."
    if failed <= failed_on_dev:
        return f"The CI fix agent did nothing: dev fails the same jobs ({', '.join(sorted(failed))})."
    return None


def api(path: str, *options: str) -> dict | list:
    command = ["gh", "api", *options, f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}"]
    return json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)


def pages(path: str) -> list:
    return api(f"{path}?per_page=100", "--paginate", "--slurp")


def failed_jobs(run_id: str) -> set[str]:
    jobs = [job for page in pages(f"actions/runs/{run_id}/jobs") for job in page["jobs"]]
    return {job["name"] for job in jobs if job["conclusion"] == "failure" and job["name"] != SUMMARY_JOB}


def main() -> None:
    number = os.environ["PR_NUMBER"]
    allowed = {login.strip() for login in os.environ["AUTHORS"].split(",")}
    pull = api(f"pulls/{number}")
    if not is_candidate(pull, os.environ["HEAD_SHA"], allowed):
        print(f"pull request {number} is not one to fix")
        return
    commits = [commit for page in pages(f"pulls/{number}/commits") for commit in page]
    dev_runs = api(DEV_RUNS)["workflow_runs"]
    reason = stop_reason(
        [commit["commit"]["author"]["name"] for commit in commits],
        failed_jobs(os.environ["GITHUB_RUN_ID"]),
        failed_jobs(dev_runs[0]["id"]) if dev_runs else set(),
    )
    if reason:
        print(reason)
        subprocess.run(["gh", "pr", "comment", number, "--body", reason], check=True)
        return
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write("run=true\n")


if __name__ == "__main__":
    main()
