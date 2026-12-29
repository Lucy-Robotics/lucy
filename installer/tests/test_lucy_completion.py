import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import install  # noqa: E402
import lucy_cli  # noqa: E402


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


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("ZDOTDIR", str(tmp_path))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setattr(install.sys, "platform", "linux")
    return tmp_path


posix = pytest.mark.skipif(sys.platform == "win32", reason="no completion on Windows")


@posix
def test_the_scripts_go_to_the_user_completion_folders_only(home, monkeypatch):
    monkeypatch.setenv("SHELL", "/bin/bash")
    assert install.install_completions(ROOT.parent, log=lambda m: None) is None
    share = home / ".local" / "share"
    assert sorted(p for p in home.rglob("*") if p.is_file()) == [
        share / "bash-completion" / "completions" / "lucy", share / "zsh" / "site-functions" / "_lucy"]


def test_windows_gets_no_completion(home, monkeypatch):
    monkeypatch.setattr(install.sys, "platform", "win32")
    assert install.install_completions(ROOT.parent, log=lambda m: None) is None
    assert not list(home.iterdir())


@pytest.fixture
def zsh(home, monkeypatch):
    if shutil.which("zsh"):
        return
    fake = home / "bin" / "zsh"
    fake.parent.mkdir()
    fake.write_text('#!/bin/sh\ngrep -q compinit "$ZDOTDIR/.zshrc" || exit 0\n'
                    'echo "$HOME/.local/share/zsh/site-functions"\necho compdef\n')
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake.parent}{os.pathsep}{os.environ['PATH']}")


@posix
def test_zsh_says_how_to_turn_completion_on_until_it_is_on(home, zsh, monkeypatch):
    monkeypatch.setenv("SHELL", "/bin/zsh")
    (home / ".zshrc").write_text("")
    notice = install.install_completions(ROOT.parent, log=lambda m: None)
    folder = home / ".local" / "share" / "zsh" / "site-functions"
    assert f"fpath=({folder} $fpath)" in notice and "compinit" in notice
    (home / ".zshrc").write_text(f"fpath=({folder} $fpath)\nautoload -Uz compinit && compinit -u\n")
    assert install.install_completions(ROOT.parent, log=lambda m: None) is None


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
