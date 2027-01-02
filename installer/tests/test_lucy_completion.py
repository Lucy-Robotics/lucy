import json
import os
import select
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import lucy_cli  # noqa: E402
import shell_startup  # noqa: E402


@pytest.fixture
def clone(tmp_path, monkeypatch):
    monkeypatch.setattr(lucy_cli, "ROOT", tmp_path)
    (tmp_path / "installer").mkdir()
    (tmp_path / "installer" / "modules.json").write_text((ROOT / "modules.json").read_text())
    (tmp_path / ".lucy").mkdir()
    (tmp_path / ".lucy" / "config.json").write_text(json.dumps({"modules": ["so_arm101_urdf", "teleop_hand"]}))
    return tmp_path


def candidates(capsys, *words):
    assert lucy_cli.main(["__complete", *words]) == 0
    return capsys.readouterr().out.split()


def test_lucy_completes_its_commands(clone, capsys):
    assert candidates(capsys) == ["add", "remove", "install", "update", "build", "new", "list", "dev", "stop", "doctor",
                                  "allow-usb", "uninstall", "help"]


def test_new_completes_the_kinds_of_modules(clone, capsys):
    assert candidates(capsys, "new") == ["robot", "addon", "program"]


def test_add_completes_the_modules_not_installed_yet(clone, capsys):
    installed = lucy_cli.module_selection.selected(clone)
    offered = candidates(capsys, "add")
    assert "gazebo" in offered and not set(offered) & set(installed)
    assert "gazebo" not in candidates(capsys, "add", "gazebo")


def test_remove_completes_the_picked_modules_but_core(clone, capsys):
    assert candidates(capsys, "remove") == ["so_arm101_urdf", "teleop_hand"]
    assert candidates(capsys, "remove", "teleop_hand") == ["so_arm101_urdf"]


def test_list_completes_the_types_once(clone, capsys):
    assert candidates(capsys, "list") == [*lucy_cli.module_types(), "all"]
    assert "robots" in candidates(capsys, "list") and candidates(capsys, "list", "robots") == []


def test_a_broken_config_completes_nothing_and_never_fails(clone, capsys):
    (clone / ".lucy" / "config.json").write_text("{broken")
    assert candidates(capsys, "remove") == []


posix = pytest.mark.skipif(sys.platform == "win32", reason="no completion on Windows")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("ZDOTDIR", "XDG_DATA_HOME", "LUCY_BIN_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(shell_startup.sys, "platform", "linux")
    return tmp_path


def turn_on(monkeypatch, shell):
    monkeypatch.setenv("SHELL", shell)
    said = []
    shell_startup.turn_on_completion(said.append)
    return said


def fake_lucy(folder):
    folder.mkdir(parents=True, exist_ok=True)
    lucy = folder / "lucy"
    lucy.write_text(f'#!/bin/sh\necho "$@" > "{folder}/args"\n[ "$2" = add ] && echo teleop_hand\n')
    lucy.chmod(0o755)


def press_tab(home, shell, typed, wanted):
    """What the terminal shows after Tab, in a real shell that read its startup file."""
    import pty  # Not on Windows.

    pid, terminal = pty.fork()
    if pid == 0:
        os.chdir(home)
        os.execvpe(shell, [shell, "-i"], {"HOME": str(home), "TERM": "xterm", "PATH": f"{home}/bin:{os.environ['PATH']}"})
    shown = b""

    def read_until(text):
        nonlocal shown
        end = time.monotonic() + 20
        while text not in shown and time.monotonic() < end:
            if select.select([terminal], [], [], 0.2)[0]:
                shown += os.read(terminal, 4096)
        return text in shown

    try:
        assert read_until(b"ready"), shown
        os.write(terminal, typed.encode() + b"\t")
        assert read_until(wanted.encode()), shown
    finally:
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
        os.close(terminal)


@posix
@pytest.mark.parametrize("shell, startup_file", [("bash", ".bashrc"), ("zsh", ".zshrc")])
def test_tab_completes_in_the_next_terminal_with_nothing_to_set_up(home, monkeypatch, shell, startup_file):
    if not shutil.which(shell):
        pytest.skip("zsh comes with macOS, not with every Linux")
    fake_lucy(home / "bin")
    (home / "my-robot").mkdir()
    for _ in range(2):
        turn_on(monkeypatch, f"/bin/{shell}")
    startup = home / startup_file
    assert startup.read_text().count("completion.") == 2, "one line, which names the script twice"
    startup.write_text(startup.read_text() + "PS1='ready> '\n")
    press_tab(home, shell, "lucy add tel", "teleop_hand")
    assert (home / "bin" / "args").read_text().strip() == "__complete add"
    press_tab(home, shell, "lucy add ./my-r", "my-robot")


@posix
def test_a_startup_file_survives_the_removal_of_the_script(home, monkeypatch):
    turn_on(monkeypatch, "/bin/bash")
    shutil.rmtree(home / ".local")
    result = subprocess.run(["sh", "-c", f". {home}/.bashrc"], capture_output=True, text=True)
    assert (result.returncode, result.stderr) == (0, "")


@pytest.mark.parametrize("platform, shell, bin_dir", [("win32", "/usr/bin/bash", ""), ("linux", "/usr/bin/fish", ""),
                                                      ("linux", "", ""), ("linux", "/bin/zsh", "/opt/bin")])
def test_other_shells_and_a_chosen_command_folder_are_left_alone(home, monkeypatch, platform, shell, bin_dir):
    monkeypatch.setattr(shell_startup.sys, "platform", platform)
    monkeypatch.setenv("LUCY_BIN_DIR", bin_dir)
    assert turn_on(monkeypatch, shell) == [] and not list(home.iterdir())


@posix
def test_an_install_goes_on_when_the_startup_file_cannot_be_written(home, monkeypatch):
    (home / ".zshrc").mkdir()
    assert turn_on(monkeypatch, "/bin/zsh") == [f"No Tab completion for lucy: cannot write {home}/.zshrc"]


@posix
def test_the_bash_script_asks_lucy_for_the_words_before_the_cursor(tmp_path):
    lucy = tmp_path / "lucy"
    lucy.write_text(f'#!/bin/sh\necho "$@" > {tmp_path / "args"}\nprintf "teleop_hand\\nteleop_leader\\ngazebo\\n"\n')
    lucy.chmod(0o755)
    script = ROOT / "completions" / "lucy.bash"
    out = subprocess.run(["bash", "-c", f'PATH={tmp_path}:$PATH; source {script}; COMP_WORDS=(lucy remove tel); '
                          'COMP_CWORD=2; _lucy; printf "%s\\n" "${COMPREPLY[@]}"'],
                         capture_output=True, text=True, check=True).stdout
    assert out.split() == ["teleop_hand", "teleop_leader"]
    assert (tmp_path / "args").read_text().strip() == "__complete remove"
