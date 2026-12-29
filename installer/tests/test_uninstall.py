"""Each test runs in a Lucy that was compiled, and in one with its packages, in a home folder of its own."""

import json
import os
import shutil
import subprocess
import sys

import pytest
from lucy_folder import INSTALLER, Lucy

posix = pytest.mark.skipif(sys.platform == "win32", reason="Lucy.exe asks the questions on Windows")
HOME_FILES = (".local/state/lucy/teleop_gamepad.json", ".cache/lucy/meshes/arm.stl",
              ".local/share/bash-completion/completions/lucy", ".local/share/zsh/site-functions/_lucy")
CONFIG = ".local/share/lucy/robots/my_arm/hardware/active.yaml"


@pytest.fixture(params=["compiled", "packages"])
def lucy(request, tmp_path):
    lucy = Lucy(tmp_path, has_packages=request.param == "packages")
    for name in list(lucy.env):
        if name.startswith("XDG_") or name in ("LUCY_BIN_DIR", "ZDOTDIR"):
            del lucy.env[name]
    if request.param == "compiled":
        upstream = tmp_path / "upstream"
        lucy.git("clone", "-q", "--bare", str(lucy.root), str(upstream), cwd=tmp_path)
        lucy.git("remote", "add", "origin", str(upstream), cwd=lucy.root)
        lucy.git("fetch", "-q", "origin", cwd=lucy.root)
    for name in (*HOME_FILES, CONFIG):
        write(tmp_path / name)
    lucy.env["USERPROFILE"] = str(tmp_path)
    if sys.platform == "win32":
        write(command(lucy), f'@"{sys.executable}" "{lucy.root}\\installer\\lucy_cli.py" %*\n')
    else:
        write(command(lucy), f"#!/bin/sh\nexec '{lucy.root}/lucy' \"$@\"\n")
    return lucy


def write(path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def command(lucy):
    return lucy.root.parent / ".local" / "bin" / ("lucy.cmd" if sys.platform == "win32" else "lucy")


def uninstall(lucy, *answers):
    """`lucy uninstall` in a terminal, where the user types these answers."""
    import pty  # Not on Windows.

    keyboard, terminal = pty.openpty()
    os.write(keyboard, "".join(f"{answer}\n" for answer in answers).encode())
    try:
        return subprocess.run([sys.executable, str(lucy.root / "installer" / "lucy_cli.py"), "uninstall"], env=lucy.env,
                              cwd=lucy.root, capture_output=True, text=True, stdin=terminal, timeout=60)
    finally:
        os.close(keyboard)
        os.close(terminal)


def left(home):
    return [name for name in (*HOME_FILES, CONFIG) if (home / name).exists()]


@posix
def test_it_removes_the_folder_and_the_home_files_but_keeps_the_configurations(lucy, tmp_path):
    result = uninstall(lucy, "y", "n")
    assert result.returncode == 0, result.stderr
    assert str(lucy.root) in result.stdout and str(tmp_path / ".cache/lucy") in result.stdout
    assert not lucy.root.exists() and not command(lucy).exists()
    assert left(tmp_path) == [CONFIG] and f"are in {tmp_path / '.local/share/lucy'}" in result.stdout


@posix
def test_the_configurations_go_only_on_a_second_yes(lucy, tmp_path):
    assert uninstall(lucy, "y", "y").returncode == 0
    assert left(tmp_path) == [] and not (tmp_path / ".local/share/lucy").exists()


@posix
@pytest.mark.parametrize("answer", ["", "n"])
def test_nothing_is_removed_without_a_yes(lucy, tmp_path, answer):
    assert uninstall(lucy, answer).returncode == 1
    assert lucy.root.exists() and command(lucy).exists() and len(left(tmp_path)) == 5


@posix
def test_nothing_is_removed_when_nobody_can_answer(lucy, tmp_path):
    result = lucy("uninstall")
    assert result.returncode == 1 and "terminal" in result.stderr
    assert lucy.root.exists() and len(left(tmp_path)) == 5


@posix
@pytest.mark.parametrize("work", ["edit", "new file", "commit", "stash", "worktree"])
def test_a_folder_with_work_of_the_user_is_kept(lucy, tmp_path, work):
    tracked = lucy.root / "pixi.toml"
    if work == "new file":
        write(lucy.modules / "robots" / "my_arm" / "module.toml")
    elif work == "worktree":
        lucy.git("worktree", "add", "-q", str(tmp_path / "beside"), cwd=lucy.root)
    else:
        tracked.write_text("mine")
    if work == "commit":
        lucy.git("commit", "-qam", "my change", cwd=lucy.root)
    if work == "stash":
        lucy.git("stash", cwd=lucy.root)
    result = uninstall(lucy, "y", "y")
    expected = {"edit": "pixi.toml", "new file": "modules/robots/my_arm/module.toml", "commit": "my change",
                "stash": "WIP on", "worktree": "other Git worktrees"}[work]
    assert result.returncode == 1 and expected in result.stderr
    assert lucy.root.exists() and len(left(tmp_path)) == 5


@posix
def test_a_folder_that_git_cannot_check_is_kept(lucy, tmp_path):
    (lucy.root / ".git" / "HEAD").write_text("broken")
    result = uninstall(lucy, "y", "y")
    assert result.returncode == 1 and "nothing was removed" in result.stderr
    assert lucy.root.exists() and len(left(tmp_path)) == 5


@posix
def test_an_added_module_blocks_only_once_the_user_changed_it(lucy, tmp_path):
    maker, added = tmp_path / "maker", lucy.modules / "addons" / "my_wave"
    write(maker / "module.toml", "")
    lucy.git("init", "-q", cwd=maker)
    lucy.git("add", ".", cwd=maker)
    lucy.git("commit", "-qm", "wave", cwd=maker)
    lucy.git("clone", "-q", str(maker), str(added), cwd=tmp_path)
    write(added / "mine.py")
    result = uninstall(lucy, "y", "n")
    assert result.returncode == 1 and "modules/addons/my_wave/mine.py" in result.stderr
    (added / "mine.py").unlink()
    assert uninstall(lucy, "y", "n").returncode == 0 and not lucy.root.exists()


@posix
def test_a_tag_of_a_release_is_not_work_of_the_user(lucy):
    lucy.git("commit", "-q", "--allow-empty", "-m", "nightly", cwd=lucy.root)
    lucy.git("tag", "nightly", cwd=lucy.root)
    lucy.git("reset", "-q", "--hard", "HEAD~1", cwd=lucy.root)
    assert uninstall(lucy, "y", "n").returncode == 0 and not lucy.root.exists()


@posix
def test_the_environment_that_the_install_writes_is_not_work_of_the_user(lucy):
    manifest = lucy.root / "pixi.toml"
    manifest.write_text("[environments]\n# <<< generated\n")
    write(lucy.root / "pixi.lock")
    lucy.git("add", ".", cwd=lucy.root)
    lucy.git("commit", "-qm", "manifest", cwd=lucy.root)
    if lucy.has_packages:
        (lucy.packages / "commit").write_text(lucy.git("rev-parse", "HEAD", cwd=lucy.root))
    else:
        lucy.git("push", "-q", "origin", "master", cwd=lucy.root)
    manifest.write_text('[environments]\nlocal = { features = [], solve-group = "lucy" }\n# <<< generated\n')
    write(lucy.root / "pixi.lock", "relocked")
    assert uninstall(lucy, "y", "n").returncode == 0 and not lucy.root.exists()


@posix
def test_what_another_lucy_uses_stays(lucy, tmp_path):
    other = tmp_path / "other"
    write(other / "installer" / "lucy_cli.py")
    write(command(lucy), f'#!/bin/sh\nexec "{sys.executable}" "{other}/installer/lucy_cli.py" "$@"\n')
    result = uninstall(lucy, "y", "y")
    assert result.returncode == 0 and str(other) in result.stdout
    assert not lucy.root.exists() and command(lucy).exists() and len(left(tmp_path)) == 5


@posix
def test_a_command_named_lucy_from_another_program_stays(lucy):
    write(command(lucy), "#!/bin/sh\necho another program\n")
    assert uninstall(lucy, "y", "n").returncode == 0
    assert command(lucy).exists()


@pytest.fixture
def running(lucy, monkeypatch):
    monkeypatch.syspath_prepend(str(INSTALLER))
    import uninstall as script

    answers = [True]
    monkeypatch.setattr(script.running_lucy, "answers", lambda: answers[0])
    return script, answers


def test_a_running_lucy_is_stopped_first(running):
    script, answers = running
    assert script.stop_running(lambda: answers.__setitem__(0, False) or 0)


def test_a_lucy_that_does_not_stop_is_not_removed(running):
    script, _ = running
    assert not script.stop_running(lambda: 1)


def script(lucy, *words):
    """As Lucy.exe calls it."""
    return subprocess.run([sys.executable, str(lucy.root / "installer" / "uninstall.py"), *words], env=lucy.env,
                          capture_output=True, text=True, check=True).stdout


def test_lucy_exe_reads_the_plan_then_removes_only_what_is_outside_the_folder(lucy, tmp_path):
    data = str(tmp_path / ".local" / "share" / "lucy")
    assert json.loads(script(lucy, "plan")) == {"work": [], "data": data}
    write(lucy.root / "mine.txt")
    assert json.loads(script(lucy, "plan"))["work"] == ["mine.txt"]
    script(lucy, "home")
    assert left(tmp_path) == [CONFIG] and not command(lucy).exists()
    script(lucy, "home", "--data")
    assert left(tmp_path) == [] and lucy.root.exists()
    shutil.rmtree(tmp_path / ".local")
    assert json.loads(script(lucy, "plan"))["data"] is None
