"""Each test runs in a Lucy that was compiled, and in one with its packages, in a home folder of its own."""

import json
import os
import shutil
import subprocess
import sys

import pytest
from lucy_folder import INSTALLER, Lucy

posix = pytest.mark.skipif(sys.platform == "win32", reason="Lucy.exe asks the questions on Windows")
HOME_FILES = (".cache/lucy/meshes/arm.stl", ".local/share/bash-completion/completions/lucy", ".local/share/zsh/site-functions/_lucy",
              ".local/share/lucy/completion.zsh")
CONFIG = ".local/share/lucy/robots/my_arm/hardware/active.yaml"
GAMEPAD = ".local/state/lucy/gamepad.json"
DATA = (CONFIG, GAMEPAD)


@pytest.fixture(params=["compiled", "packages"])
def lucy(request, tmp_path):
    lucy = Lucy(tmp_path, has_packages=request.param == "packages")
    for name in list(lucy.env):
        if name.startswith("XDG_") or name in ("LUCY_BIN_DIR", "LUCY_DATA_DIR", "LUCY_CACHE_DIR", "ZDOTDIR"):
            del lucy.env[name]
    if request.param == "compiled":
        upstream = tmp_path / "upstream"
        lucy.git("clone", "-q", "--bare", str(lucy.root), str(upstream), cwd=tmp_path)
        lucy.git("remote", "add", "origin", str(upstream), cwd=lucy.root)
        lucy.git("fetch", "-q", "origin", cwd=lucy.root)
    else:
        use_packages(lucy)
    for name in (*HOME_FILES, *DATA):
        write(tmp_path / name)
    lucy.env["USERPROFILE"] = str(tmp_path)
    if sys.platform == "win32":
        write(command(lucy), f'@"{sys.executable}" "{lucy.root}\\installer\\lucy_cli.py" %*\n')
    else:
        write(command(lucy), f"#!/bin/sh\nexec '{lucy.root}/lucy' \"$@\"\n")
    return lucy


def use_packages(lucy):
    """What an install and each start do."""
    run_python(lucy, lucy.root / "installer", "import packages; packages.changed_files()")


def run_python(lucy, folder, code):
    subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(folder)!r}); {code}"], cwd=lucy.root,
                   env=lucy.env, capture_output=True, check=True)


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
    return [name for name in (*HOME_FILES, *DATA) if (home / name).exists()]


@posix
def test_it_removes_the_folder_and_the_home_files_but_keeps_the_configurations(lucy, tmp_path):
    result = uninstall(lucy, "y", "n")
    assert result.returncode == 0, result.stderr
    assert str(lucy.root) in result.stdout and str(tmp_path / ".cache/lucy") in result.stdout
    assert not lucy.root.exists() and not command(lucy).exists()
    assert left(tmp_path) == [*DATA]
    assert f"are in {tmp_path / '.local/share/lucy'} and {tmp_path / '.local/state/lucy'}." in result.stdout


@posix
def test_the_buttons_of_the_gamepad_are_kept_with_the_configurations(lucy, tmp_path):
    assert uninstall(lucy, "y", "n").returncode == 0 and (tmp_path / GAMEPAD).exists()


@posix
@pytest.mark.parametrize("from_file", [False, True])
def test_the_folders_that_the_user_chose_are_the_ones_removed(lucy, tmp_path, from_file):
    chosen = {"LUCY_DATA_DIR": str(tmp_path / "mydata"), "LUCY_CACHE_DIR": str(tmp_path / "mycache")}
    write(tmp_path / "mydata" / "robots" / "active.yaml")
    write(tmp_path / "mycache" / "meshes" / "arm.stl")
    write(tmp_path / "mycache" / "of_another_program")
    write(tmp_path / "mydata" / "of_another_program")
    if from_file:
        (lucy.root / ".git" / "info" / "exclude").write_text(".env\n")
        write(lucy.root / ".env", "".join(f"{name}={value}\n" for name, value in chosen.items()))
    else:
        lucy.env.update(chosen)
    result = uninstall(lucy, "y", "y")
    assert result.returncode == 0 and str(tmp_path / "mydata") in result.stdout
    assert os.listdir(tmp_path / "mydata") == os.listdir(tmp_path / "mycache") == ["of_another_program"]
    assert (tmp_path / CONFIG).exists()


@posix
def test_a_cache_folder_that_holds_the_data_is_kept(lucy, tmp_path):
    lucy.env["LUCY_CACHE_DIR"] = str(tmp_path / ".local")
    assert uninstall(lucy, "y", "n").returncode == 0 and (tmp_path / CONFIG).exists()


@posix
def test_the_recordings_stay_when_the_cache_is_in_the_same_folder(lucy, tmp_path):
    lucy.env.update(LUCY_CACHE_DIR=str(tmp_path / "both"), LUCY_DATA_DIR=str(tmp_path / "both"))
    write(tmp_path / "both" / "robots" / "active.yaml")
    assert uninstall(lucy, "y", "n").returncode == 0 and (tmp_path / "both" / "robots" / "active.yaml").exists()


@posix
def test_a_folder_of_lucy_that_holds_the_data_is_kept(lucy, tmp_path):
    lucy.env["LUCY_DATA_DIR"] = ".lucy/data"
    mine = lucy.root / ".lucy" / "data" / "recordings" / "wave.jsonl"
    write(mine)
    (lucy.root / ".git" / "info" / "exclude").write_text(".lucy\n")
    result = uninstall(lucy, "y", "n")
    assert result.returncode == 1 and ".lucy/data" in result.stderr and mine.exists()
    assert [item for item in json.loads(script(lucy, "plan"))["work"] if item.endswith(".lucy/data")]


@posix
def test_nothing_is_asked_about_data_that_does_not_exist(lucy, tmp_path):
    shutil.rmtree(tmp_path / ".local" / "share" / "lucy" / "robots")
    shutil.rmtree(tmp_path / ".local" / "state" / "lucy")
    run_python(lucy, lucy.root / "installer", "import clones; clones.remember(clones.ROOT)")
    assert json.loads(script(lucy, "plan"))["data"] is None
    result = uninstall(lucy, "y")
    assert result.returncode == 0 and "configurations" not in result.stdout
    assert not (tmp_path / ".local" / "state" / "lucy").exists()
    assert not (tmp_path / ".local" / "share" / "lucy").exists()


@posix
@pytest.mark.parametrize("has_another", [False, True])
def test_only_the_line_of_the_completion_leaves_the_startup_file(lucy, tmp_path, has_another):
    mine = "alias ll='ls -l'\n"
    startup = tmp_path / ".zshrc"
    write(startup, mine)
    lucy.env["SHELL"] = "/bin/zsh"
    script_of_the_install = [sys.executable, str(lucy.root / "installer" / "shell_startup.py")]
    subprocess.run(script_of_the_install, check=True, env=lucy.env, capture_output=True)
    startup.write_text(startup.read_text() + "export MINE=1\n")
    with_completion = startup.read_text()
    assert "completion.zsh" in with_completion
    if has_another:
        other = tmp_path / "other"
        write(other / "installer" / "lucy_cli.py")
        write(command(lucy), f"#!/bin/sh\nexec '{other}/lucy' \"$@\"\n")
    assert uninstall(lucy, "y", "n").returncode == 0
    assert startup.read_text() == (with_completion if has_another else f"{mine}export MINE=1\n")


def test_it_runs_on_a_python_without_tomllib(lucy):
    run_python(lucy, lucy.root / "installer", "sys.modules['tomllib'] = None; import uninstall; uninstall.work(); uninstall.user_data()")


@posix
def test_the_configurations_go_only_on_a_second_yes(lucy, tmp_path):
    assert uninstall(lucy, "y", "y").returncode == 0
    assert left(tmp_path) == [] and not (tmp_path / ".local/share/lucy").exists()


@posix
@pytest.mark.parametrize("answer", ["", "n"])
def test_nothing_is_removed_without_a_yes(lucy, tmp_path, answer):
    assert uninstall(lucy, answer).returncode == 1
    assert lucy.root.exists() and command(lucy).exists() and len(left(tmp_path)) == 6


@posix
def test_nothing_is_removed_when_nobody_can_answer(lucy, tmp_path):
    result = lucy("uninstall")
    assert result.returncode == 1 and "terminal" in result.stderr
    assert lucy.root.exists() and len(left(tmp_path)) == 6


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
    assert lucy.root.exists() and len(left(tmp_path)) == 6


@posix
def test_a_module_of_the_user_in_a_folder_without_git_is_kept(lucy, tmp_path):
    shutil.rmtree(lucy.root / ".git")
    mine = lucy.modules / "robots" / "my_arm"
    write(mine / "module.toml")
    result = uninstall(lucy, "y", "y")
    assert result.returncode == 1 and "modules/robots/my_arm/" in result.stderr
    assert json.loads(script(lucy, "plan"))["work"] == ["modules/robots/my_arm/"]
    shutil.rmtree(mine)
    assert uninstall(lucy, "y", "n").returncode == 0 and not lucy.root.exists()


@posix
def test_a_release_compiled_in_place_of_its_packages_is_not_work_of_the_user(lucy):
    shutil.rmtree(lucy.packages, ignore_errors=True)  # As install.py does.
    result = uninstall(lucy, "y", "n")
    assert result.returncode == 0, result.stderr


@posix
def test_a_folder_that_git_cannot_check_is_kept(lucy, tmp_path):
    (lucy.root / ".git" / "HEAD").write_text("broken")
    result = uninstall(lucy, "y", "y")
    assert result.returncode == 1 and "nothing was removed" in result.stderr
    assert lucy.root.exists() and len(left(tmp_path)) == 6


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
        use_packages(lucy)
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
    assert not lucy.root.exists() and command(lucy).exists() and len(left(tmp_path)) == 6


@posix
@pytest.mark.parametrize("folder", ["other", "l'autre"])
@pytest.mark.parametrize("before", ["#!/bin/sh\nexec '{}/lucy' \"$@\"\n", '#!/bin/sh\nexec "python3" "{}/installer/lucy_cli.py" "$@"\n'])
def test_the_lucy_installed_before_this_one_gets_its_command_back(lucy, tmp_path, folder, before):
    other = tmp_path / folder
    write(other / "installer" / "lucy_cli.py", "raise SystemExit('not with this Python')")
    write(other / "lucy", "#!/bin/sh\necho the other one\n")
    (other / "lucy").chmod(0o755)
    write(command(lucy), before.format(str(other).replace("'", "'\\''") if "exec '" in before else other))
    if lucy.has_packages:
        assert lucy("install").returncode == 0
        write(command(lucy), f"#!/bin/sh\nexec '{lucy.root}/lucy' \"$@\"\n")  # As install.sh does.
    else:
        run_python(lucy, INSTALLER.parent, f"import install; install.install_lucy_command({str(lucy.root)!r})")
    result = uninstall(lucy, "y", "y")
    assert result.returncode == 0 and str(other) in result.stdout, result.stderr
    assert not lucy.root.exists() and len(left(tmp_path)) == 6
    command(lucy).chmod(0o755)
    assert subprocess.run([command(lucy)], env=lucy.env, capture_output=True, text=True).stdout == "the other one\n"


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
    data = f"{tmp_path / '.local' / 'share' / 'lucy'} and {tmp_path / '.local' / 'state' / 'lucy'}"
    assert json.loads(script(lucy, "plan")) == {"work": [], "data": data}
    write(lucy.root / "mine.txt")
    assert json.loads(script(lucy, "plan"))["work"] == ["mine.txt"]
    script(lucy, "home")
    assert left(tmp_path) == [*DATA] and not command(lucy).exists()
    script(lucy, "home", "--data")
    assert left(tmp_path) == [] and lucy.root.exists()
    shutil.rmtree(tmp_path / ".local")
    assert json.loads(script(lucy, "plan"))["data"] is None
