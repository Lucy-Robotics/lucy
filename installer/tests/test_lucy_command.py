import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import install  # noqa: E402
import lucy_cli  # noqa: E402


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shim")
def test_the_unix_shim_runs_lucy_cli_of_this_clone_with_its_arguments(tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_BIN_DIR", str(tmp_path))
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    assert install.install_lucy_command(ROOT.parent, log=lambda m: None) is None
    out = subprocess.run([str(tmp_path / "lucy"), "list"], capture_output=True, text=True, check=True).stdout
    assert "core" in out and "Pixi environment:" in out


def test_the_windows_shim_and_the_path_hint(tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_BIN_DIR", str(tmp_path / "bin"))
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setattr(install.sys, "platform", "win32")
    monkeypatch.setattr(install, "add_to_user_path", lambda d: True)
    warning = install.install_lucy_command(tmp_path / "clone", log=lambda m: None)
    shim = (tmp_path / "bin" / "lucy.cmd").read_bytes().decode()
    assert shim.startswith(f'@"{sys.executable}" "') and shim.endswith('lucy_cli.py" %*\r\n')
    assert "added to your PATH" in warning
    monkeypatch.setattr(install.sys, "platform", "linux")
    assert 'export PATH="' in install.install_lucy_command(tmp_path / "clone", log=lambda m: None)


@pytest.fixture
def clone(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(lucy_cli, "ROOT", tmp_path)
    monkeypatch.setattr(lucy_cli, "install_py", lambda *a: calls.append(list(a)) or 0)
    (tmp_path / "installer").mkdir(parents=True)
    (tmp_path / "installer" / "modules.json").write_text((ROOT / "modules.json").read_text())
    return tmp_path, calls


def _select(root, picks):
    (root / ".lucy").mkdir(exist_ok=True)
    (root / ".lucy" / "config.json").write_text(json.dumps({"modules": picks}))
    installed = lucy_cli.module_selection.resolve(picks, lucy_cli.module_selection.catalog(root))
    (root / ".lucy" / "installed.json").write_text(json.dumps({"modules": installed}))


def test_add_picks_a_module_and_install_installs_the_selection(clone):
    root, calls = clone
    _select(root, ["so_arm101_urdf"])
    assert lucy_cli.main(["add", "teleop_hand"]) == 0
    assert lucy_cli.main(["install"]) == 0
    assert calls == [["--modules", "so_arm101_urdf,teleop_hand"], []]


def test_remove_drops_a_module_and_refuses_core(clone, capsys):
    root, calls = clone
    _select(root, ["teleop_hand", "so_arm101_urdf"])
    assert lucy_cli.main(["remove", "teleop_hand"]) == 0
    assert calls == [["--modules", "so_arm101_urdf"]]
    assert lucy_cli.main(["remove", "core"]) == 2
    assert lucy_cli.main(["remove", "nope"]) == 2
    assert "core is always installed" in capsys.readouterr().err


def test_without_a_saved_selection_remove_starts_from_every_module(clone):
    root, calls = clone
    assert lucy_cli.main(["remove", "gazebo"]) == 0
    assert "gazebo" not in calls[0][1].split(",") and "hardware" in calls[0][1].split(",")


def test_update_pulls_then_installs(clone, monkeypatch):
    root, calls = clone
    (root / ".git").mkdir()
    ran = []
    monkeypatch.setattr(lucy_cli, "run", lambda cmd, env=None: ran.append(cmd) or 0)
    assert lucy_cli.main(["update"]) == 0
    assert ran == [["git", "pull", "--ff-only"]] and calls == [[]]


def test_no_command_opens_the_control_center(monkeypatch):
    ran = []
    monkeypatch.setattr(lucy_cli, "run", lambda cmd, env=None: ran.append(cmd) or 0)
    assert lucy_cli.main([]) == 0 and lucy_cli.main(["-ws", "1"]) == 0
    assert ran[0][-1].endswith("Lucy.py") and ran[1][-2:] == ["-ws", "1"]


def test_removing_hardware_drops_the_firmwares_and_drivers_it_brought(clone, capsys):
    root, calls = clone
    _select(root, ["hardware", "so_arm101_urdf"])
    assert lucy_cli.main(["remove", "feetech"]) == 2
    assert "cannot remove feetech: needed by host" in capsys.readouterr().err
    assert lucy_cli.main(["remove", "hardware"]) == 0
    assert calls == [["--modules", "so_arm101_urdf"]]
    assert "- hardware, host, feetech, serial" in capsys.readouterr().out


def test_adding_a_module_already_picked_reinstalls_after_a_failed_install(clone):
    root, calls = clone
    _select(root, ["teleop_hand"])
    assert lucy_cli.main(["add", "teleop_hand"]) == 0
    assert calls == [["--modules", "teleop_hand"]]


def test_a_malformed_config_is_reported_not_overwritten(clone, capsys):
    root, calls = clone
    _select(root, ["teleop_hand"])
    (root / ".lucy" / "config.json").write_text('{"modules": [teleop_hand]}')
    assert lucy_cli.main(["add", "poses"]) == 2
    assert "config.json" in capsys.readouterr().err and not calls
    assert (root / ".lucy" / "config.json").read_text() == '{"modules": [teleop_hand]}'


def test_a_selection_saved_without_picks_picks_all_but_firmwares_and_drivers(clone):
    root, calls = clone
    (root / ".lucy").mkdir()
    (root / ".lucy" / "installed.json").write_text(json.dumps(
        {"modules": ["core", "hardware", "host", "feetech", "serial", "so_arm101_urdf"]}))
    assert lucy_cli.main(["remove", "hardware"]) == 0
    assert calls == [["--modules", "core,so_arm101_urdf"]]


@pytest.fixture
def built_clone(clone, monkeypatch):
    root, _calls = clone
    _select(root, ["so_arm101_urdf"])
    python = root / ".pixi" / "envs" / lucy_cli.module_selection.current_environment(root) / "bin" / "python"
    for file in (python, root / "install" / "setup.bash"):
        file.parent.mkdir(parents=True)
        file.touch()
    execs = []
    monkeypatch.setattr(lucy_cli.sys, "platform", "linux")
    monkeypatch.setattr(lucy_cli.os, "chdir", lambda path: None)
    monkeypatch.setattr(lucy_cli.os, "execve", lambda *call: execs.append(call))
    return root, python, execs


def test_demo_runs_the_demo_with_the_python_of_the_installed_environment(built_clone):
    root, python, execs = built_clone
    lucy_cli.main(["demo"])
    [(executable, argv, env)] = execs
    assert executable == python and argv == [str(python), "-m", "launcher.demo"]
    assert env["LUCY_TMUX_SESSION"] == "lucy_demo"


def test_demo_names_the_command_that_adds_the_missing_robot(built_clone, capsys):
    root, python, execs = built_clone
    _select(root, ["teleop_hand"])
    assert lucy_cli.main(["demo"]) == 1
    assert "lucy add so_arm101_urdf" in capsys.readouterr().err and not execs


def test_demo_asks_to_install_a_clone_that_is_not_built(built_clone, capsys):
    root, python, execs = built_clone
    (root / "install" / "setup.bash").unlink()
    assert lucy_cli.main(["demo"]) == 1
    assert "lucy install" in capsys.readouterr().err and not execs


def test_demo_points_to_the_app_on_windows(built_clone, monkeypatch, capsys):
    root, python, execs = built_clone
    monkeypatch.setattr(lucy_cli.sys, "platform", "win32")
    assert lucy_cli.main(["demo"]) == 1
    assert "Lucy.exe" in capsys.readouterr().err and not execs
