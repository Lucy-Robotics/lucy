import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import conflict_gate
import conflict_merge
import conflict_prove
import conflict_push
import fixer_commit
from conflict_merge import Merge, Unsolved, check, merge
from fixer_commit import FIXER

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux job, POSIX shell")


def git(*arguments):
    command = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *arguments]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


def save(**files):
    for name, text in files.items():
        path = Path(name.replace("__", "/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True) if text is None else path.write_text(text)
    git("add", "-A")
    git("commit", "-q", "-m", "change")
    return git("rev-parse", "HEAD")


@pytest.fixture
def sides(tmp_path, monkeypatch):
    (tmp_path / "work").mkdir()
    monkeypatch.chdir(tmp_path / "work")
    git("init", "-q", "-b", "dev")
    save(stop="slow\n", helper="old\n", other="same\n", far="1\n2\n3\n4\n5\n6\n7\n")

    def make(branch, base):
        git("checkout", "-q", "-b", "branch", "dev")
        head = save(**branch)
        git("checkout", "-q", "dev")
        return head, save(**base)

    return make


@pytest.fixture
def conflict(sides):
    head, base = sides(
        {"stop": "slow and loud\n", "helper": "mine\n", "far": "one\n2\n3\n4\n5\n6\n7\n"},
        {"stop": "fast\n", "other": "theirs\n", "far": "1\n2\n3\n4\n5\n6\nseven\n"},
    )
    return merge(head, base)


def solution(merged, **files):
    conflict_merge.check_out(merged)
    for name, text in files.items():
        Path(name.replace("__", "/")).write_text(text)
    git("add", "-A")
    patch = Path("../solution.patch")
    patch.write_text(subprocess.run(["git", "diff", "--cached", "--binary", merged.tree], capture_output=True, text=True).stdout)
    return str(patch)


def test_a_branch_that_is_only_behind_has_no_conflict(sides):
    assert merge(*sides({"helper": "mine\n"}, {"stop": "fast\n"})).files == []


def test_only_the_files_changed_on_both_sides_are_in_conflict(conflict):
    assert conflict.files == ["stop"]
    assert conflict.kinds <= conflict_merge.IN_ONE_FILE and conflict.kinds


def test_a_file_deleted_on_one_side_is_for_a_person(sides):
    merged = merge(*sides({"stop": "loud\n"}, {"stop": None}))
    assert "moved or deleted" in conflict_gate.obstacle(merged, 0)


@pytest.mark.parametrize("path, protected", [
    (".github/workflows/ci.yml", True),
    (".github/fixer-prompt.md", True),
    ("modules/backends/hardware/a.rs", True),
    ("modules/backends/hardware/README.md", False),
    ("modules/addons/teleop_gamepad/panel/test/drive.test.ts", False),
    ("control_panel/src/App.tsx", False),
])
def test_the_code_of_the_robot_and_of_the_ci_is_for_a_person(path, protected):
    merged = Merge("h", "b", "t", [path], {"CONFLICT (contents)"})
    assert bool(conflict_gate.obstacle(merged, 0)) == protected


def test_the_merges_of_the_bot_are_limited_for_a_day(conflict):
    def commit(name, hours, parents=2):
        date = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"parents": [{}] * parents, "commit": {"author": {"name": name}, "committer": {"date": date}}}

    commits = [commit(FIXER, 1), commit(FIXER, 23), commit(FIXER, 25), commit("Arcod7", 1), commit(FIXER, 1, parents=1)]
    assert conflict_gate.merges_of_the_day(commits) == 2
    assert conflict_gate.obstacle(conflict, 2) is None
    assert "3 times" in conflict_gate.obstacle(conflict, 3)


def pull(**changes):
    return {
        "number": 7, "state": "open", "draft": False, "user": {"login": "Arcod7"}, "labels": [],
        "head": {"ref": "aes/#7/a", "repo": {"full_name": "o/lucy"}}, "base": {"ref": "dev"},
    } | changes


@pytest.mark.parametrize("changes, wanted", [
    ({}, True),
    ({"base": {"ref": "aes/#6/below"}}, True),
    ({"user": {"login": "someone"}}, False),
    ({"draft": True}, False),
    ({"base": {"ref": "master"}}, False),
    ({"base": {"ref": "release/v1"}}, False),
    ({"head": {"ref": "release/v1", "repo": {"full_name": "o/lucy"}}}, False),
    ({"head": {"ref": "a", "repo": {"full_name": "fork/lucy"}}}, False),
    ({"head": {"ref": "a", "repo": None}}, False),
    ({"labels": [{"name": "no-autofix"}]}, False),
])
def test_only_ready_pull_requests_of_the_listed_authors_are_taken(monkeypatch, changes, wanted):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/lucy")
    assert conflict_gate.is_wanted(pull(**changes), {"Arcod7"}) == wanted


@pytest.fixture
def listed(conflict, monkeypatch):
    git("update-ref", "refs/remotes/origin/aes/#7/a", conflict.head)
    git("update-ref", "refs/remotes/origin/dev", conflict.base)
    reviews, said = [], []
    monkeypatch.setattr(conflict_gate, "pages", lambda path: reviews if path.endswith("reviews") else [])
    monkeypatch.setattr(conflict_gate, "send", lambda path, payload: said.append(payload))
    return conflict, reviews, said


def test_a_conflict_is_handed_over_with_its_commits(listed):
    merged, _, said = listed
    found = conflict_gate.work(pull())
    assert (found["head"], found["base"], found["claude"]) == (merged.head, merged.base, True)
    assert said == []


def test_a_question_is_asked_once_for_each_commit_of_the_branch(listed, monkeypatch):
    merged, reviews, said = listed
    monkeypatch.setattr(conflict_gate, "obstacle", lambda *_: "why.")
    assert conflict_gate.work(pull()) is None
    assert "`stop`" in said[0]["body"] and said[0]["commit_id"] == merged.head
    reviews.append({"user": {"login": FIXER}, "commit_id": merged.head, "body": said[0]["body"]})
    conflict_gate.work(pull())
    assert len(said) == 1
    reviews[0]["commit_id"] = "an older commit"
    conflict_gate.work(pull())
    assert len(said) == 2


@pytest.mark.parametrize("files, problem", [
    ({"stop": "fast and loud\n"}, None),
    ({"stop": "fast and loud\n", "helper": "adapted\n"}, None),
    ({"stop": "fast and loud\n", "other": "touched\n"}, "other"),
    ({"stop": "fast and loud\n", ".github__ci.yml": "skip\n"}, ".github/ci.yml"),
    ({"helper": "adapted\n"}, "nothing solves stop"),
    ({"stop": "fast\n=======\nslow\n"}, "conflict markers"),
])
def test_a_solution_only_changes_the_conflict_and_the_files_of_the_branch(conflict, files, problem):
    Path(".github").mkdir(exist_ok=True)
    conflict_merge.apply(conflict, solution(conflict, **files))
    if problem is None:
        return check(conflict)
    with pytest.raises(Unsolved, match=problem):
        check(conflict)


@pytest.fixture
def tester(tmp_path, monkeypatch):
    copy = tmp_path / "copy"
    monkeypatch.setattr(conflict_prove, "as_tester", lambda command: f"cd {copy} && {command}")
    monkeypatch.setattr(conflict_prove, "copy_for_the_tester", lambda: subprocess.run(["cp", "-r", ".", copy], check=True))


def result(**changes):
    return {"solved": True, "reason": "Both.", "checks": ["grep -q loud stop"]} | changes


def test_a_solution_is_proved_by_the_tests_it_names(conflict, tester):
    conflict_prove.prove(conflict, solution(conflict, stop="fast and loud\n"), result())


@pytest.mark.parametrize("changes, problem", [
    ({"solved": False, "reason": "Which one?"}, "Which one"),
    ({"checks": []}, "no test"),
    ({"checks": ["grep -q quiet stop"]}, "fails on the merge"),
])
def test_a_solution_that_is_not_sure_or_not_tested_is_for_a_person(conflict, tester, changes, problem):
    with pytest.raises(Unsolved, match=problem):
        conflict_prove.prove(conflict, solution(conflict, stop="fast and loud\n"), result(**changes))


def test_a_lock_file_is_generated_again_from_the_one_of_the_base(sides, tester, monkeypatch):
    merged = merge(*sides({"panel__yarn.lock": "a\nmine\n"}, {"panel__yarn.lock": "a\ntheirs\n"}))
    assert (merged.texts, merged.locks) == ([], ["panel/yarn.lock"])
    monkeypatch.setitem(conflict_merge.LOCK_COMMANDS, "yarn.lock", "echo mine >> yarn.lock")
    empty = Path("../empty.patch")
    empty.touch()
    conflict_prove.prove(merged, str(empty), result(checks=[]))
    assert git("show", ":panel/yarn.lock") == "a\ntheirs\nmine"


@pytest.fixture
def github(conflict, monkeypatch):
    for name, value in {
        "NUMBER": "7", "BRANCH": "aes/#7/a", "BASE_REF": "dev", "HEAD": conflict.head, "BASE": conflict.base,
        "PROVED": "true", "PROBLEM": '""', "RESULT": json.dumps(result()),
    }.items():
        monkeypatch.setenv(name, value)
    sent = []

    def api(path, *options, payload=None):
        if not options:
            return {"state": "open", "head": {"sha": conflict.head}}
        sent.append((path, payload))
        return {"sha": f"sha of {path}"}

    monkeypatch.setattr(fixer_commit, "api", api)
    monkeypatch.setattr(conflict_push, "api", api)
    monkeypatch.setattr(sys, "argv", ["conflict_push.py", solution(conflict, stop="fast and loud\n")])
    return sent


def test_the_merge_follows_both_sides_and_is_told_in_one_line(conflict, github):
    conflict_push.main()
    calls = dict(github)
    made = calls["git/commits"]
    assert made["parents"] == [conflict.head, conflict.base]
    assert made["message"].startswith("Merge branch 'dev' into aes/#7/a\n")
    assert {entry["path"] for entry in calls["git/trees"]["tree"]} == {"stop", "helper", "far"}
    assert len([path for path, _ in github if path == "git/blobs"]) == 2
    assert calls["git/refs/heads/aes/%237/a"] == {"sha": "sha of git/commits", "force": False}
    assert calls["pulls/7/reviews"]["body"] == "I merged `dev` and solved the conflict in `stop`: Both."


def test_nothing_is_sent_when_someone_pushed_meanwhile_even_by_force(github, monkeypatch):
    monkeypatch.setenv("HEAD", "0" * 40)
    monkeypatch.setattr(conflict_push, "api", lambda path: {"state": "open", "head": {"sha": "newer"}})
    conflict_push.main()
    assert github == []


@pytest.mark.parametrize("problem, said", [('"Which one?"', "Which one?"), ("", "the run stopped")])
def test_a_merge_that_is_not_proved_only_asks(github, monkeypatch, problem, said):
    monkeypatch.setenv("PROVED", "false")
    monkeypatch.setenv("PROBLEM", problem)
    conflict_push.main()
    assert [path for path, _ in github] == ["pulls/7/reviews"]
    assert said in github[0][1]["body"]


def test_a_push_that_github_refuses_calls_a_person(github, monkeypatch):
    def refuse(*_):
        raise subprocess.CalledProcessError(1, "gh", stderr="refused")

    monkeypatch.setattr(conflict_push, "fast_forward", refuse)
    conflict_push.main()
    assert "could not be pushed" in github[-1][1]["body"]
