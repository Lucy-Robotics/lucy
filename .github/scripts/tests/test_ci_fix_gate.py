import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ci_fix_gate import FIXER, is_candidate, stop_reason, tries_in_a_row


def pull(**changes):
    return {"state": "open", "draft": False, "head": {"sha": "abc"}, "user": {"login": "Arcod7"}} | changes


def test_a_ready_pull_request_of_an_allowed_author_is_a_candidate():
    assert is_candidate(pull(), "abc", {"Arcod7"})


@pytest.mark.parametrize("changes", [
    {"state": "closed"}, {"draft": True}, {"head": {"sha": "newer"}}, {"user": {"login": "someone"}},
])
def test_a_closed_draft_outdated_or_foreign_pull_request_is_not(changes):
    assert not is_candidate(pull(**changes), "abc", {"Arcod7"})


def test_a_commit_from_a_person_gives_the_agent_new_tries():
    assert tries_in_a_row(["Arcod7", FIXER, FIXER]) == 2
    assert tries_in_a_row([FIXER, FIXER, "Arcod7"]) == 0
    assert tries_in_a_row([FIXER, "Arcod7", FIXER]) == 1


def test_it_stops_after_two_tries():
    assert stop_reason(["Arcod7", FIXER], {"lint"}, set()) is None
    assert "after 2 tries" in stop_reason(["Arcod7", FIXER, FIXER], {"lint"}, set())


def test_it_stops_when_dev_fails_every_job_the_pull_request_fails():
    assert "dev fails the same jobs (lint)" in stop_reason(["Arcod7"], {"lint"}, {"lint", "api"})
    assert stop_reason(["Arcod7"], {"lint", "panel"}, {"lint"}) is None


def test_it_stops_when_a_job_was_cancelled_and_none_failed():
    assert "no job failed" in stop_reason(["Arcod7"], set(), {"lint"})
