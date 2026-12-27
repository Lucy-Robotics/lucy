import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "ci_fix_push.sh"

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux job, POSIX shell")


def git(folder, *arguments):
    command = ["git", "-c", "user.name=t", "-c", "user.email=t@t", *arguments]
    return subprocess.run(command, cwd=folder, check=True, capture_output=True, text=True).stdout.strip()


def push(tmp_path, changed, subject):
    git(tmp_path, "init", "-q", "--bare", "origin")
    git(tmp_path, "clone", "-q", "origin", "work")
    work = tmp_path / "work"
    git(work, "commit", "-q", "--allow-empty", "-m", "start")
    (work / changed).parent.mkdir(exist_ok=True)
    (work / changed).write_text("fixed\n")
    git(work, "add", "-A")
    (tmp_path / "fix.patch").write_text(git(work, "diff", "--cached", "--binary") + "\n")
    git(work, "reset", "-q", "--hard")
    env = {**os.environ, "RUNNER_TEMP": str(tmp_path), "SUBJECT": subject, "BRANCH": "fix"}
    return subprocess.run(["bash", str(SCRIPT)], cwd=work, env=env, capture_output=True, text=True)


@pytest.mark.parametrize("subject, expected", [
    ("fix(panel): label the button", "fix(panel): label the button"),
    ("Fixed it!", "fix(ci): repair the failing checks"),
])
def test_the_fix_is_pushed_under_a_subject_of_the_team(tmp_path, subject, expected):
    assert push(tmp_path, "panel/a.txt", subject).returncode == 0
    assert git(tmp_path / "origin", "log", "-1", "--format=%an %s", "fix") == f"lucy-ci-fix {expected}"


def test_a_fix_that_edits_the_ci_is_refused(tmp_path):
    result = push(tmp_path, ".github/ci.yml", "fix(ci): skip the tests")
    assert result.returncode == 1
    assert "refused" in result.stdout
    assert git(tmp_path / "origin", "branch", "--list") == ""
