import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fixer_gate
from fixer_commit import FIXER
from fixer_gate import MAX_TRIES, ci_remarks, coderabbit_remarks, is_candidate, outcome, tries_in_a_row

BUG = {"kind": "bug", "path": "a.py", "line": 2, "text": "It breaks."}
COPY = {"kind": "duplication", "path": "b.py", "line": 3, "text": "Twice."}


def pull(**changes):
    head = {"sha": "abc", "ref": "aes/#1/fix"}
    return {"state": "open", "draft": False, "head": head, "base": {"ref": "dev"}, "user": {"login": "Arcod7"}} | changes


def test_a_ready_pull_request_of_the_team_or_of_the_fixer_is_a_candidate():
    assert is_candidate(pull(), {"Arcod7"})
    assert is_candidate(pull(user={"login": FIXER}), {"Arcod7"})


@pytest.mark.parametrize("changes", [{"state": "closed"}, {"draft": True}, {"user": {"login": "someone"}}])
def test_a_closed_draft_or_foreign_pull_request_is_not(changes):
    assert not is_candidate(pull(**changes), {"Arcod7"})


@pytest.mark.parametrize("changes", [{"base": {"ref": "master"}}, {"head": {"sha": "abc", "ref": "release/v1.0.0"}}])
def test_the_fixer_leaves_release_branches_and_master_alone(changes):
    assert not is_candidate(pull(**changes), {"Arcod7"})


def test_a_commit_from_a_person_gives_the_fixer_new_tries():
    assert tries_in_a_row(["Arcod7", FIXER, FIXER]) == 2
    assert tries_in_a_row([FIXER, FIXER, "Arcod7"]) == 0


def test_ci_is_fixed_only_when_the_pull_request_broke_it():
    assert "failed: lint, panel." in ci_remarks({"panel", "lint"}, {"lint"})[0]["text"]
    assert ci_remarks({"lint"}, {"lint", "api"}) == []
    assert ci_remarks(set(), {"lint"}) == []


def test_after_too_many_tries_a_person_is_called_only_when_ci_fails():
    assert json.loads(outcome([BUG, COPY], MAX_TRIES - 1)["remarks"]) == [BUG, COPY]
    assert outcome([BUG, COPY], MAX_TRIES) == {}
    assert outcome(ci_remarks({"lint"}, set()), MAX_TRIES)["ask"].endswith("These CI jobs failed: lint.")
    assert outcome([], 0) == {}


def thread(id, review, body, resolved=False):
    comment = {"body": body, "pullRequestReview": {"databaseId": review}}
    return {"id": id, "isResolved": resolved, "path": "a.py", "line": None, "originalLine": 4, "comments": {"nodes": [comment]}}


def test_the_open_threads_of_one_coderabbit_review_become_remarks():
    body = "**Use another folder.**\n<details>prompt</details><!-- cr-indicator-types:potential_issue -->"
    threads = [thread("T1", 7, body), thread("T2", 7, "Shorter."), thread("T3", 8, body), thread("T4", 7, body, True)]
    assert coderabbit_remarks(threads, 7) == [
        {"kind": "bug", "path": "a.py", "line": 4, "text": "**Use another folder.**", "thread": "T1"},
        {"kind": "cleanup", "path": "a.py", "line": 4, "text": "Shorter.", "thread": "T2"},
    ]


def test_the_code_quoted_by_coderabbit_is_kept():
    text = "Stop when `a < 3`, or `b -> c` and `Map<string, number>`."
    found = coderabbit_remarks([thread("T1", 7, f"<sub><img src='x'></sub>{text}<br>")], 7)
    assert found[0]["text"] == text


def test_the_jobs_that_dev_fails_have_the_names_of_a_pull_request(monkeypatch):
    failed = {"e2e.yml": {"Workspace (ubuntu-latest)", "modules / gazebo (linux)"}, "ci.yml": {"lint"}}
    monkeypatch.setattr(fixer_gate, "api", lambda path: {"workflow_runs": [{"id": path.split("/")[2]}]})
    monkeypatch.setattr(fixer_gate, "failed_jobs", failed.get)
    assert fixer_gate.failed_on_dev() == {
        "lint", "E2E minimal / Minimal (ubuntu-latest)", "E2E minimal / modules / gazebo (linux)"}


def test_the_job_names_the_gate_translates_exist():
    workflows = Path(__file__).resolve().parents[2] / "workflows"
    for file, name in (("ci.yml", "E2E minimal"), ("e2e-minimal.yml", "Minimal (${{"), ("e2e.yml", "Workspace (${{")):
        assert f"    name: {name}" in (workflows / file).read_text(encoding="utf-8")


@pytest.mark.parametrize("review, runs", [("", False), ("7", True)])
def test_a_newer_commit_stops_the_fix_of_a_ci_run_but_not_of_a_coderabbit_review(tmp_path, monkeypatch, review, runs):
    monkeypatch.setattr(fixer_gate, "api", lambda path: pull(head={"sha": "newer", "ref": "aes/#1/fix"}))
    monkeypatch.setattr(fixer_gate, "pages", lambda path: [])
    monkeypatch.setattr(fixer_gate, "find_remarks", lambda number: [BUG])
    output = tmp_path / "output"
    output.touch()
    for name, value in {"PR_NUMBER": "1", "HEAD_SHA": "abc", "AUTHORS": "Arcod7, x", "REVIEW_ID": review, "GITHUB_OUTPUT": str(output)}.items():
        monkeypatch.setenv(name, value)
    fixer_gate.main()
    assert ("run=true" in output.read_text()) == runs
    assert ("sha=newer" in output.read_text()) == runs
