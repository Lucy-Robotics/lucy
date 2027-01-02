import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fixer_prove
from fixer_prove import MOVES_THE_ROBOT, can_move_the_robot, settle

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
    return {"remark": 0, "verdict": "fixed", "reason": "Seen.", "tests": ["test.sh"], "command": "bash test.sh"} | changes


def settled(patch_file, *verdicts, remarks=(BUG,), checks=("bash other.sh",)):
    return settle(list(remarks), {"verdicts": list(verdicts), "checks": list(checks)}, patch_file)


def run_main(tmp_path, monkeypatch, patch_file):
    output = tmp_path / "output"
    monkeypatch.setenv("REMARKS", json.dumps([BUG]))
    monkeypatch.setenv("RESULT", json.dumps({"subject": "", "checks": [], "verdicts": [verdict()]}))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setattr(sys, "argv", ["fixer_prove.py", patch_file])
    fixer_prove.main()
    return output.read_text()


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
    assert answer["verdict"] == "left" and problem in answer["reason"]


def test_a_cleanup_or_a_text_needs_no_test_of_its_own_but_the_checks_must_pass():
    alone = verdict(tests=[], command="")
    for remark in (BUG | {"kind": "duplication"}, BUG | {"path": "docs/a.md"}):
        assert settled(patch(add="# same\necho $(($1 - $2))\n"), alone, remarks=[remark])[0]["verdict"] == "fixed"
        git("reset", "-q", "--hard")
    assert settled(patch(add="echo 5\n"), alone, remarks=[remark])[0]["verdict"] == "left"
    git("reset", "-q", "--hard")
    assert "no test was run" in settled(patch(add="echo 5\n"), alone, remarks=[remark], checks=[])[0]["reason"]


def test_the_fix_of_a_ci_failure_can_be_in_the_test_that_failed():
    Path("test.sh").write_text('[ "$(bash add.sh 2 1)" = 7 ]\n')
    git("add", "-A")
    git("commit", "-q", "-m", "an outdated test")
    ci = {"kind": "ci", "path": "", "line": 0, "text": "test failed"}
    assert settled(patch(test='[ "$(bash add.sh 2 1)" = 1 ]\n'), verdict(), remarks=[ci])[0]["verdict"] == "fixed"


@pytest.mark.parametrize("path, moves", [
    ("modules/backends/hardware/drivers/a.cpp", True),
    ("modules/drivers/control_chain/scripts/a.sh", True),
    ("modules/robots/so_arm101_urdf/config/a.yaml", True),
    ("modules/addons/teleop_hand/ros/a.py", True),
    ("modules/core/config_pipeline/lucy_config_pipeline/core/control_arbitration.py", True),
    ("control_panel/src/Utils/motorOverheat.utils.ts", True),
    ("control_panel/src/Services/ros/handlers/JointTorque.handler.ts", True),
    ("modules/core/supervisor/test/test_a.py", False),
    ("modules/core/README.md", False),
    ("control_panel/src/Components/Page.tsx", False),
    ("installer/tasks.py", False),
])
def test_code_that_can_move_the_robot_is_known_by_its_place(path, moves):
    assert can_move_the_robot(path) == moves


def test_every_place_that_can_move_the_robot_exists():
    root = Path(__file__).resolve().parents[3]
    for place in MOVES_THE_ROBOT:
        assert list(root.glob(f"{place.rstrip('/')}*")), place


def test_a_proved_fix_of_code_that_can_move_the_robot_is_fixed_and_says_so(tmp_path, monkeypatch):
    fix = patch(add="echo $(($1 + $2))\n", modules__core__a="exit 0\n", test=TEST)
    output = run_main(tmp_path, monkeypatch, fix)
    assert "fixed<<END_OF_fixed\ntrue\n" in output and "robot<<END_OF_robot\ntrue\n" in output
    assert "ask<<END_OF_ask\n\nEND_OF_ask" in output


def test_a_ci_failure_without_a_fix_calls_a_person_and_a_remark_without_an_answer_is_left():
    ci = {"kind": "ci", "path": "", "line": 0, "text": "lint failed"}
    answers = settled("unused", verdict(verdict="rejected"), remarks=[ci, BUG])
    assert [answer["verdict"] for answer in answers] == ["human", "left"]


def test_an_empty_patch_is_never_a_fix(tmp_path, monkeypatch):
    Path("../fix.patch").touch()
    output = run_main(tmp_path, monkeypatch, "../fix.patch")
    assert "fixed<<END_OF_fixed\nfalse\n" in output and "robot<<END_OF_robot\nfalse\n" in output
    assert "- **Left** `add.sh:1`: Seen." in output
