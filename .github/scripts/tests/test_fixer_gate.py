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
    ready = {"state": "open", "draft": False, "labels": [], "head": head, "base": {"ref": "dev"}, "user": {"login": "Arcod7"}}
    return ready | changes


def labels(*names):
    return [{"name": name} for name in names]


def test_a_ready_pull_request_of_the_team_or_of_the_fixer_is_a_candidate():
    assert is_candidate(pull(), {"Arcod7"})
    assert is_candidate(pull(user={"login": FIXER}), {"Arcod7"})


@pytest.mark.parametrize("changes", [{"state": "closed"}, {"draft": True}, {"user": {"login": "someone"}}])
def test_a_closed_draft_or_foreign_pull_request_is_not(changes):
    assert not is_candidate(pull(**changes), {"Arcod7"})


def test_the_labels_decide_for_the_fixer():
    assert is_candidate(pull(draft=True, labels=labels("ci")), {"Arcod7"})
    assert not is_candidate(pull(labels=labels("no-autofix")), {"Arcod7"})
    assert not is_candidate(pull(draft=True, labels=labels("ci", "no-autofix")), {"Arcod7"})


@pytest.mark.parametrize("changes", [{"base": {"ref": "master"}}, {"head": {"sha": "abc", "ref": "release/v1.0.0"}}])
def test_the_fixer_leaves_release_branches_and_master_alone(changes):
    assert not is_candidate(pull(**changes), {"Arcod7"})
    assert not is_candidate(pull(labels=labels("ci"), **changes), {"Arcod7"})


def test_a_commit_from_a_person_gives_the_fixer_new_tries():
    assert tries_in_a_row(["Arcod7", FIXER, FIXER]) == 2
    assert tries_in_a_row([FIXER, FIXER, "Arcod7"]) == 0


def test_ci_is_fixed_only_when_the_pull_request_broke_it():
    assert "failed: lint, panel." in ci_remarks({"panel", "lint"}, {"lint"})[0]["text"]
    assert ci_remarks({"lint"}, {"lint", "api"}) == []
    assert ci_remarks(set(), {"lint"}) == []


def test_after_too_many_tries_a_person_is_called_for_what_is_serious():
    assert json.loads(outcome([BUG, COPY], MAX_TRIES - 1)["remarks"]) == [BUG, COPY]
    asked = outcome([BUG, COPY], MAX_TRIES)["ask"]
    assert "a.py It breaks." in asked and "b.py" not in asked
    assert outcome([COPY], MAX_TRIES) == {}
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
