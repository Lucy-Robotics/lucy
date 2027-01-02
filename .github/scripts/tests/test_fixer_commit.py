import base64
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fixer_commit

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux job, POSIX file modes")


def git(*arguments):
    command = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *arguments]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def sent(tmp_path, monkeypatch):
    """A repository with two files, and the calls to GitHub instead of GitHub."""
    monkeypatch.chdir(tmp_path)
    git("init", "-q")
    Path("old.txt").write_text("old\n")
    Path("run.sh").write_text("exit 1\n")
    Path("run.sh").chmod(0o755)
    git("add", "-A")
    git("commit", "-q", "-m", "start")
    calls = []

    def api(path, *options, payload):
        calls.append((options[1], path, payload))
        return {"sha": f"sha of {path}"}

    monkeypatch.setattr(fixer_commit, "api", api)
    return calls


def run(monkeypatch, subject, *options):
    git("add", "-A")
    Path("../fix.patch").write_text(git("diff", "--cached", "--binary"))
    git("reset", "-q", "--hard")
    monkeypatch.setattr(sys, "argv", ["fixer_commit.py", "../fix.patch", "aes/#7/a", subject, *options])
    fixer_commit.main()


def test_the_commit_holds_the_changed_new_and_deleted_files(sent, monkeypatch):
    Path("run.sh").write_text("exit 0\n")
    Path("new é.bin").write_bytes(b"\0\1")
    Path("old.txt").unlink()
    run(monkeypatch, "fix(panel): label the button")
    entries = {entry["path"]: entry for entry in sent[2][2]["tree"]}
    assert entries["run.sh"]["mode"] == "100755"
    assert entries["old.txt"]["sha"] is None
    assert {base64.b64decode(call[2]["content"]) for call in sent[:2]} == {b"exit 0\n", b"\0\1"}
    assert set(entries) == {"run.sh", "new é.bin", "old.txt"}


def test_the_branch_moves_only_forward_and_its_name_is_escaped(sent, monkeypatch):
    Path("run.sh").write_text("exit 0\n")
    run(monkeypatch, "fix(panel): label the button")
    head = git("rev-parse", "HEAD").strip()
    (_, _, made), moved = sent[-2:]
    assert made["parents"] == [head]
    assert made["message"].startswith("fix(panel): label the button\n\nSigned-off-by: lucy-fixer[bot] <")
    assert not {"author", "committer"} & set(made)
    assert moved == ("PATCH", "git/refs/heads/aes/%237/a", {"sha": "sha of git/commits", "force": False})


def test_a_new_branch_is_created(sent, monkeypatch):
    Path("run.sh").write_text("exit 0\n")
    run(monkeypatch, "fix(panel): label the button", "--new")
    assert sent[-1] == ("POST", "git/refs", {"ref": "refs/heads/aes/#7/a", "sha": "sha of git/commits"})


def test_a_subject_outside_the_rules_of_the_team_is_replaced(sent, monkeypatch, capsys):
    Path("run.sh").write_text("exit 0\n")
    run(monkeypatch, "Fixed it!")
    assert capsys.readouterr().out == "fix(ci): repair the failing checks\n"


def test_a_fix_that_edits_the_ci_is_refused(sent, monkeypatch):
    Path(".github").mkdir()
    Path(".github/ci.yml").write_text("skip")
    with pytest.raises(SystemExit, match="refused"):
        run(monkeypatch, "fix(ci): skip the tests")
    assert sent == []


def test_a_fix_that_adds_a_comment_is_refused_with_its_line(sent, monkeypatch):
    Path("stop.py").write_text("stop = 1\n# It stops.\n")
    with pytest.raises(SystemExit, match="stop.py:2: # It stops."):
        run(monkeypatch, "fix(panel): stop")
    assert sent == []
