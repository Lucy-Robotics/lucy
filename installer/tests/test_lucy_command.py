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


@pytest.fixture(autouse=True)
def state_of_the_test(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shim")
def test_the_unix_shim_runs_lucy_cli_of_this_clone_with_its_arguments(tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_BIN_DIR", str(tmp_path))
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    assert install.install_lucy_command(ROOT.parent, log=lambda m: None) is None
    out = subprocess.run([str(tmp_path / "lucy"), "list"], capture_output=True, text=True, check=True).stdout
    assert "core" in out and "Pixi environment:" in out


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shim")
def test_the_unix_shim_says_when_its_python_is_gone(tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_BIN_DIR", str(tmp_path))
    monkeypatch.setattr(install.sys, "executable", "/gone/python3")
    install.install_lucy_command(ROOT.parent, log=lambda m: None)
    result = subprocess.run([str(tmp_path / "lucy")], capture_output=True, text=True)
    assert result.returncode == 1 and "/gone/python3 not found" in result.stderr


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


@pytest.mark.parametrize("platform, shell, startup_file", [
    ("linux", "/bin/bash", ".bashrc"), ("linux", "/usr/bin/zsh", ".zshrc"),
    ("darwin", "/bin/zsh", ".zshrc"), ("darwin", "/bin/bash", None), ("linux", "/usr/bin/fish", None),
])
def test_the_lucy_folder_is_added_once_to_the_shell_startup_file(tmp_path, monkeypatch, platform, shell, startup_file):
    monkeypatch.setattr(install.sys, "platform", platform)
    monkeypatch.setattr(install.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("SHELL", shell)
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.delenv("LUCY_BIN_DIR", raising=False)
    monkeypatch.delenv("ZDOTDIR", raising=False)
    if startup_file:
        (tmp_path / startup_file).write_text("alias ll='ls -l'")
    for _ in range(2):
        warning = install.install_lucy_command(tmp_path / "clone", log=lambda m: None)
    if startup_file is None:
        assert 'export PATH="' in warning and not list(tmp_path.glob(".*rc"))
        return
    lines = (tmp_path / startup_file).read_text().splitlines()
    assert lines[0] == "alias ll='ls -l'" and "open a new terminal" in warning
    assert lines.count(f'export PATH="{tmp_path / ".local" / "bin"}:$PATH"') == 1


def test_the_start_command_is_a_full_path_until_the_terminal_finds_lucy(tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_BIN_DIR", str(tmp_path))
    monkeypatch.setattr(install.shutil, "which", lambda name: None)
    assert Path(install.start_command()).parent == tmp_path
    monkeypatch.setattr(install.shutil, "which", lambda name: "/somewhere/lucy")
    assert install.start_command() == "lucy"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has its own pixi folder")
def test_lucy_finds_pixi_before_its_folder_is_on_the_path(tmp_path, monkeypatch):
    pixi = tmp_path / ".pixi" / "bin" / "pixi"
    pixi.parent.mkdir(parents=True)
    pixi.write_text("#!/bin/sh\nexit 7\n")
    pixi.chmod(0o755)
    monkeypatch.setattr(lucy_cli.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    assert lucy_cli.run(["pixi"]) == 7


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_ctrl_c_stops_what_would_come_after_the_command(monkeypatch):
    command = "import os, signal; os.kill(os.getppid(), signal.SIGINT); os.kill(os.getpid(), signal.SIGINT)"
    with pytest.raises(KeyboardInterrupt):
        lucy_cli.run([sys.executable, "-c", command])
    monkeypatch.setattr(lucy_cli, "command", lambda args: lucy_cli.run([sys.executable, "-c", command]))
    assert lucy_cli.main(["update"]) == 130


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_lucy_ends_after_the_command_that_lucyd_stops(tmp_path):
    """lucyd kills the rest of the group as soon as lucy ends."""
    ended = tmp_path / "ended"
    command = ("import os, pathlib, signal, sys, time;"
               f"signal.signal(signal.SIGTERM, lambda *_: (time.sleep(0.3), pathlib.Path({str(ended)!r}).touch(), sys.exit(0)));"
               "os.killpg(0, signal.SIGTERM); time.sleep(5)")
    lucy = f"import sys; sys.path.insert(0, {str(ROOT)!r}); import lucy_cli; lucy_cli.run([sys.executable, '-c', {command!r}])"
    stopped = subprocess.run([sys.executable, "-c", lucy], start_new_session=True)
    assert ended.is_file() and stopped.returncode == 143


@pytest.fixture
def clone(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(lucy_cli, "ROOT", tmp_path)
    monkeypatch.setattr(lucy_cli, "install_modules", lambda *a: calls.append(list(a)) or 0)
    monkeypatch.setattr(lucy_cli, "restart_running_lucy", lambda: False)
    monkeypatch.setattr(lucy_cli, "in_lucy", lambda *script: 0)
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


def test_add_asks_lucy_to_start_on_the_added_modules(clone, monkeypatch):
    root, calls = clone
    _select(root, ["so_arm101_urdf"])
    requests = []
    monkeypatch.setattr(lucy_cli, "request_switch", requests.append)
    monkeypatch.setattr(lucy_cli, "restart_running_lucy", lambda: False)
    assert lucy_cli.main(["add", "robocar_urdf", "gazebo"]) == 0
    assert requests == [["robocar_urdf", "gazebo"]]


def test_remove_drops_a_module_and_refuses_core(clone, capsys):
    root, calls = clone
    _select(root, ["teleop_hand", "so_arm101_urdf"])
    assert lucy_cli.main(["remove", "teleop_hand"]) == 0
    assert calls == [["--modules", "so_arm101_urdf"]]
    assert lucy_cli.main(["remove", "core"]) == 2
    assert lucy_cli.main(["remove", "nope"]) == 2
    assert "core is always installed" in capsys.readouterr().err


def test_the_panel_adds_and_removes_modules_in_one_install(clone):
    root, calls = clone
    _select(root, ["teleop_hand", "poses", "so_arm101_urdf"])
    assert lucy_cli.main(["__change", "random+-poses+reset+-teleop_hand"]) == 0
    assert calls == [["--modules", "so_arm101_urdf,random,reset"]]


def test_without_a_saved_selection_remove_starts_from_every_module(clone):
    root, calls = clone
    assert lucy_cli.main(["remove", "gazebo"]) == 0
    assert "gazebo" not in calls[0][1].split(",") and "hardware" in calls[0][1].split(",")


def test_update_pulls_then_installs(clone, monkeypatch):
    root, calls = clone
    (root / ".git").mkdir()
    ran = []
    monkeypatch.setattr(lucy_cli, "run", lambda cmd, env=None: ran.append(cmd) or 0)
    monkeypatch.setattr(lucy_cli, "in_lucy", lambda *script: ran.append(list(script)) or 0)
    assert lucy_cli.main(["update"]) == 0
    assert ran == [["git", "pull", "--ff-only"], ["installer/module_commands.py", "update"]] and calls == [[]]


def test_build_rebuilds_like_the_old_rebuild_entry(clone):
    _, calls = clone
    assert lucy_cli.main(["build"]) == 0
    assert calls == [["build-only"]]


def test_no_command_opens_the_launch_screen(monkeypatch):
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
    assert "- hardware, host, control_chain, feetech, serial" in capsys.readouterr().out


@pytest.mark.parametrize("removed, kept, dropped", [
    ("hardware", "mujoco", "hardware, host, feetech, serial"),
    ("mujoco", "hardware", "mujoco"),
])
def test_the_control_chain_stays_for_the_backend_that_stays(clone, capsys, removed, kept, dropped):
    root, calls = clone
    _select(root, ["hardware", "mujoco", "so_arm101_urdf"])
    assert lucy_cli.main(["remove", removed]) == 0
    assert calls == [["--modules", f"{kept},so_arm101_urdf"]]
    assert f"  - {dropped}\n" in capsys.readouterr().out
    _select(root, [kept, "so_arm101_urdf"])
    assert lucy_cli.main(["remove", kept]) == 0
    assert "control_chain" in capsys.readouterr().out


def test_adding_an_installed_module_or_removing_a_missing_one_does_nothing(clone, capsys):
    root, calls = clone
    _select(root, ["teleop_hand"])
    assert lucy_cli.main(["add", "teleop_hand"]) == 0
    assert lucy_cli.main(["remove", "gazebo", "poses"]) == 0
    assert not calls
    out = capsys.readouterr().out
    assert "teleop_hand is already installed, nothing to do. lucy install builds everything again." in out
    assert "gazebo, poses are not installed, nothing to do." in out
    assert lucy_cli.main(["add", "nope"]) == 2 and not calls


def test_only_the_modules_that_change_are_installed(clone, capsys):
    root, calls = clone
    _select(root, ["teleop_hand"])
    assert lucy_cli.main(["add", "teleop_hand", "poses"]) == 0
    assert calls == [["--modules", "teleop_hand,poses"]]
    assert "  + poses" in capsys.readouterr().out


def test_a_change_restarts_a_running_lucy_once_its_install_succeeds(clone, monkeypatch, capsys):
    root, calls = clone
    _select(root, ["so_arm101_urdf"])
    restarts = []
    monkeypatch.setattr(lucy_cli, "restart_running_lucy", lambda: restarts.append(1) or True)
    assert lucy_cli.main(["add", "teleop_hand"]) == 0
    assert "Restarting the running Lucy to load teleop_hand." in capsys.readouterr().out
    _select(root, ["so_arm101_urdf", "teleop_hand"])
    assert lucy_cli.main(["add", "teleop_hand"]) == 0
    monkeypatch.setattr(lucy_cli, "install_modules", lambda *a: 1)
    assert lucy_cli.main(["remove", "teleop_hand"]) == 1
    assert restarts == [1] and "Restarting" not in capsys.readouterr().out


def test_a_change_reloads_the_running_lucy_once_its_install_succeeds(clone, monkeypatch):
    root, _ = clone
    _select(root, ["so_arm101_urdf"])
    scripts = []
    monkeypatch.setattr(lucy_cli, "in_lucy", lambda *script: scripts.append(script) or 0)
    assert lucy_cli.main(["add", "teleop_hand"]) == 0
    assert scripts == [("installer/running_lucy.py", "reload")]
    monkeypatch.setattr(lucy_cli, "install_modules", lambda *a: 1)
    assert lucy_cli.main(["add", "teleop_gamepad"]) == 1 and len(scripts) == 1


@pytest.mark.parametrize("has_packages", [True, False])
@pytest.mark.parametrize("failure", [0, 1])
def test_the_sizes_are_written_again_once_the_install_succeeds(monkeypatch, has_packages, failure):
    ran = []
    monkeypatch.setattr(lucy_cli, "uses_packages", lambda: has_packages)
    monkeypatch.setattr(lucy_cli, "run", lambda command, *_: ran.append(" ".join(command)) or failure)
    monkeypatch.setattr(lucy_cli, "in_lucy", lambda *script: ran.append(" ".join(script)) or failure)
    assert lucy_cli.install_modules() == failure
    assert ("installer/module_sizes.py" in ran) is (failure == 0)


def test_a_change_says_nothing_more_when_no_lucy_runs(clone, capsys):
    root, calls = clone
    _select(root, ["teleop_hand", "so_arm101_urdf"])
    assert lucy_cli.main(["remove", "teleop_hand"]) == 0
    assert "Restarting" not in capsys.readouterr().out


def test_the_restart_request_goes_to_the_launcher_of_this_clone_only_when_one_runs(tmp_path, monkeypatch):
    request = tmp_path / "restart"
    monkeypatch.setenv("LUCY_RESTART_FILE", str(request))
    monkeypatch.syspath_prepend(str(lucy_cli.ROOT))
    import launcher.instance

    monkeypatch.setattr(launcher.instance, "clone_launcher_running", lambda: False)
    assert not lucy_cli.restart_running_lucy() and not request.exists()
    monkeypatch.setattr(launcher.instance, "clone_launcher_running", lambda: True)
    assert lucy_cli.restart_running_lucy()
    assert request.read_text() == str(lucy_cli.ROOT)


def test_adding_a_module_installed_for_another_saves_the_pick_without_installing(clone):
    root, calls = clone
    _select(root, ["hardware", "so_arm101_urdf"])
    assert lucy_cli.main(["add", "feetech"]) == 0
    assert not calls
    assert json.loads((root / ".lucy" / "config.json").read_text())["modules"] == ["hardware", "feetech", "so_arm101_urdf"]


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
        {"modules": ["core", "lucy", "hardware", "host", "feetech", "serial", "so_arm101_urdf"]}))
    assert lucy_cli.main(["remove", "hardware"]) == 0
    assert calls == [["--modules", "core,lucy,so_arm101_urdf"]]


def _listed(capsys, *args):
    assert lucy_cli.main(["list", *args]) == 0
    return [line[4:].split()[0] for line in capsys.readouterr().out.splitlines() if line.startswith("[")][:-1]


def test_list_shows_one_type_and_all_shows_every_module(clone, capsys):
    root, _ = clone
    _select(root, ["so_arm101_urdf"])
    robots = [m["id"] for m in lucy_cli.module_selection.catalog(root)["modules"] if m["module_type"] == "robot"]
    assert _listed(capsys, "robots") == robots == _listed(capsys, "robot")
    assert _listed(capsys) == _listed(capsys, "all") == lucy_cli.module_selection.module_ids(lucy_cli.module_selection.catalog(root))


def test_list_keeps_each_module_on_one_terminal_line(clone, capsys, monkeypatch):
    monkeypatch.setattr(lucy_cli.shutil, "get_terminal_size", lambda: os.terminal_size((60, 24)))
    assert lucy_cli.main(["list", "backends"]) == 0
    rows = [line for line in capsys.readouterr().out.splitlines() if line.startswith("[")]
    assert rows and all(len(line) <= 60 for line in rows)
    assert any(line.endswith("…") for line in rows)


def test_list_refuses_an_unknown_type_and_names_the_valid_ones(clone, capsys):
    with pytest.raises(SystemExit) as exit_info:
        lucy_cli.main(["list", "toasters"])
    assert exit_info.value.code == 2
    assert "robots" in capsys.readouterr().err


def test_the_help_lists_every_command(clone, capsys):
    for args in (["help"], ["--help"], ["-h"]):
        assert lucy_cli.main(args) == 0
        out = capsys.readouterr().out
        assert [name for name in lucy_cli.build_parser()[1] if f"\n    lucy {name} " not in out] == []


def test_the_help_shows_the_list_types_and_an_example(clone, capsys, monkeypatch):
    monkeypatch.setenv("COLUMNS", "200")
    assert lucy_cli.main(["help"]) == 0
    with pytest.raises(SystemExit):
        lucy_cli.main(["help", "list"])
    out = capsys.readouterr().out
    assert "list the modules, or one type: lucy list robots" in out
    assert all(kind in out for kind in ("robots", "addons", "backends", "all (default: all)", "example: lucy list robots"))
