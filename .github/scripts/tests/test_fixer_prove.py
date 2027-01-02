import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fixer_prove
from fixer_prove import settle

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux job, POSIX shell")

BUG = {"kind": "bug", "path": "add.sh", "line": 1, "text": "It subtracts."}
TEST = '[ "$(bash add.sh 1 2)" = 3 ]\n'


def git(*arguments):
    command = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *arguments]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


@pytest.fixture(autouse=True)
def repository(tmp_path, monkeypatch):
    (tmp_path / "work").mkdir()
    monkeypatch.chdir(tmp_path / "work")
    git("init", "-q")
    Path("add.sh").write_text("echo $(($1 - $2))\n")
    Path("other.sh").write_text("bash add.sh 2 0 | grep -q 2\n")
    git("add", "-A")
    git("commit", "-q", "-m", "start")


def patch(**files):
    for name, text in files.items():
        path = Path(name.replace("__", "/") + ".sh")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git("add", "-A")
    Path("../fix.patch").write_text(git("diff", "--cached", "--binary"))
    git("reset", "-q", "--hard")
    return "../fix.patch"


def verdict(**changes):
    return {
        "remark": 0, "verdict": "fixed", "headline": "It subtracts.", "happens": "Seen.", "choices": [], "try": "", "details": "Run.",
        "tests": ["test.sh"], "command": "bash test.sh",
    } | changes


def settled(patch_file, *verdicts, remarks=(BUG,), checks=("bash other.sh",)):
    return settle(list(remarks), {"verdicts": list(verdicts), "checks": list(checks)}, patch_file)


def test_a_fix_whose_test_fails_before_and_passes_after_is_proved():
    assert settled(patch(add="echo $(($1 + $2))\n", test=TEST), verdict())[0]["verdict"] == "fixed"
    assert "+" in Path("add.sh").read_text()


@pytest.mark.parametrize("files, changes, problem", [
    ({"add": "echo $(($1 + $2))\n", "test": "true\n"}, {}, "already passes without the fix"),
    ({"add": "echo $(($1 * $2))\n", "test": TEST}, {}, "`bash test.sh` fails with the fix"),
    ({"add": "echo 3\n", "test": TEST}, {}, "`bash other.sh` fails with the fix"),
    ({"add": "echo $(($1 + $2))\n"}, {"tests": [], "command": ""}, "no test of the patch"),
    ({"add": "echo 5\n", "test": "true\n"}, {"tests": []}, "no test of the patch"),
    ({"add": "echo 5\n", "test": "true\n"}, {"tests": ["./test.sh"]}, "no test of the patch"),
])
def test_a_fix_without_a_proof_is_not_pushed(files, changes, problem):
    answer = settled(patch(**files), verdict(**changes))[0]
    assert answer["verdict"] == "left" and problem in answer["happens"] and answer["details"] == "Seen. Run."


def test_a_cleanup_or_a_text_needs_no_test_of_its_own_but_the_checks_must_pass():
    alone = verdict(tests=[], command="")
    for remark in (BUG | {"kind": "duplication"}, BUG | {"path": "docs/a.md"}):
        assert settled(patch(add="# same\necho $(($1 - $2))\n"), alone, remarks=[remark])[0]["verdict"] == "fixed"
        git("reset", "-q", "--hard")
    assert settled(patch(add="echo 5\n"), alone, remarks=[remark])[0]["verdict"] == "left"
    git("reset", "-q", "--hard")
    assert "no test was run" in settled(patch(add="echo 5\n"), alone, remarks=[remark], checks=[])[0]["happens"]


def test_the_fix_of_a_ci_failure_can_be_in_the_test_that_failed():
    Path("test.sh").write_text('[ "$(bash add.sh 2 1)" = 7 ]\n')
    git("add", "-A")
    git("commit", "-q", "-m", "an outdated test")
    ci = {"kind": "ci", "path": "", "line": 0, "text": "test failed"}
    assert settled(patch(test='[ "$(bash add.sh 2 1)" = 1 ]\n'), verdict(), remarks=[ci])[0]["verdict"] == "fixed"


@pytest.mark.parametrize("place", ["backends__hardware__drivers", "drivers__control_chain__scripts", "robots__so_arm101_urdf__config", "addons__teleop_hand__ros"])
def test_code_that_moves_the_robot_is_left_to_a_person(place):
    answer = settled(patch(**{f"modules__{place}__a": "exit 0\n"}, test=TEST), verdict())[0]
    assert answer["verdict"] == "try"


def test_a_remark_without_an_answer_is_left():
    answers = settled("unused", verdict(verdict="rejected"), remarks=[BUG, BUG])
    assert [answer["verdict"] for answer in answers] == ["rejected", "left"]


def test_an_empty_patch_is_never_a_fix(tmp_path, monkeypatch):
    Path("../fix.patch").touch()
    output = tmp_path / "output"
    monkeypatch.setenv("REMARKS", json.dumps([BUG]))
    monkeypatch.setenv("RESULT", json.dumps({"subject": "", "checks": [], "verdicts": [verdict()]}))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    for name in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "HEAD_SHA"):
        monkeypatch.setenv(name, "x")
    monkeypatch.setattr(sys, "argv", ["fixer_prove.py", "../fix.patch"])
    fixer_prove.main()
    assert re.search(r"^fixed<<.*\nfalse\n", output.read_text(), re.MULTILINE)
    assert "- **Not fixed**, [`add.sh:1`](x/x/blob/x/add.sh#L1): Seen." in output.read_text()
