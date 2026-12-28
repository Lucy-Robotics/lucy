"""The prebuilt Lucy needs what a clone needs: these files repeat it, so they must not drift."""

import hashlib
import json
import os
import socket
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path

import pytest
import yaml

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file())
PREBUILT = ROOT / "installer" / "prebuilt"
sys.path[:0] = [str(ROOT / "installer"), str(PREBUILT)]
import build_workspace  # noqa: E402
import module_selection  # noqa: E402
import write_workspace  # noqa: E402

URL = "https://example.org/v1"
BUILD_ONLY = {"lld", "libclang", "libclang13", "pkg-config"}


@pytest.fixture
def packages(tmp_path):
    built = [tmp_path / "osx-arm64" / "lucy-1-h1_0.conda", tmp_path / "win-64" / "lucy-1-h2_0.conda"]
    for package in built:
        package.parent.mkdir()
        package.write_bytes(package.name.encode())
    return built


def is_build_only(package):
    return package in BUILD_ONLY or package.startswith("colcon-")


def package_module_features():
    catalog = module_selection.catalog()
    installed = module_selection.resolve(build_workspace.picks(catalog), catalog)
    return [m["id"] for m in catalog["modules"] if m["pixi_feature"] and m["id"] in installed]


def feature_dependencies(selector=None):
    features = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))["feature"]
    tables = [features[name] for name in package_module_features()]
    if selector:
        tables = [table.get("target", {}).get(selector, {}) for table in tables]
    return {name for table in tables for name in table.get("dependencies", {}) if not is_build_only(name)}


def recipe_run_dependencies(condition=None):
    recipe = yaml.safe_load((PREBUILT / "recipe.yaml").read_text(encoding="utf-8"))
    run = recipe["requirements"]["run"]
    if condition:
        return {entry["then"].split()[0] for entry in run if isinstance(entry, dict) and entry["if"] == condition}
    return {entry.split()[0] for entry in run if isinstance(entry, str)}


def test_the_package_depends_on_what_its_modules_need():
    # The packages built against the mutex depend on it, so the recipe only names it to build.
    assert recipe_run_dependencies() == feature_dependencies() - {"ros2-distro-mutex"} | {"python"}
    assert recipe_run_dependencies("osx") == feature_dependencies("osx-arm64")
    assert recipe_run_dependencies("win") == feature_dependencies("win-64")


def test_each_platform_downloads_its_own_package_and_checks_it(packages):
    manifest = tomllib.loads(write_workspace.render(packages, URL))
    for package in packages:
        assert manifest["target"][package.parent.name]["dependencies"]["lucy"] == {
            "url": f"{URL}/{package.name}", "sha256": hashlib.sha256(package.name.encode()).hexdigest()}


def test_an_installed_lucy_uses_the_platforms_and_channels_of_a_clone(packages):
    clone = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))["workspace"]
    installed = tomllib.loads(write_workspace.render(packages, URL))["workspace"]
    assert all(platform in clone["platforms"] for platform in installed["platforms"])
    assert (installed["channels"], installed["requires-pixi"]) == (clone["channels"], clone["requires-pixi"])


def test_an_installed_lucy_uses_the_dds_settings_of_a_clone():
    clone = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))
    windows = (PREBUILT / "activate.bat").read_text(encoding="utf-8")
    for name in ("RMW_IMPLEMENTATION", "CYCLONEDDS_URI"):
        assert f'@set "{name}={clone["target"]["win"]["activation"]["env"][name]}"' in windows
    macos = clone["feature"]["core"]["target"]["osx-arm64"]["activation"]["env"]
    unix = (PREBUILT / "activate.sh").read_text(encoding="utf-8")
    assert f'export RMW_IMPLEMENTATION={macos["RMW_IMPLEMENTATION"]}\n' in unix


def test_the_archive_holds_all_an_installed_lucy_needs(tmp_path):
    for name in ("pixi.toml", "pixi.lock", *write_workspace.LAUNCHERS):
        (tmp_path / name).write_text(name)
    write_workspace.pack(tmp_path)
    with tarfile.open(tmp_path / write_workspace.ARCHIVE) as archive:
        assert archive.getnames() == ["pixi.toml", "pixi.lock", "lucy", "lucy.cmd"]


@pytest.mark.skipif(sys.platform == "win32", reason="the POSIX launcher")
@pytest.mark.parametrize("args, expected", [([], "run --locked emulator"), (["hardware", "x"], "run --locked hardware x")])
def test_launcher_runs_the_emulator_unless_given_a_task(tmp_path, args, expected):
    fake = tmp_path / "pixi"
    fake.write_text('#!/bin/sh\necho "$@"\n')
    fake.chmod(0o755)
    run = subprocess.run([str(PREBUILT / "lucy"), *args], capture_output=True, text=True,
                         env={**os.environ, "PIXI_HOME": str(tmp_path), "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"}, check=True)
    assert run.stdout.strip() == expected


@pytest.mark.skipif(sys.platform != "win32", reason="the Windows launcher")
@pytest.mark.parametrize("args, expected", [([], "run --locked emulator"), (["hardware", "x"], "run --locked hardware x")])
def test_windows_launcher_runs_the_emulator_unless_given_a_task(tmp_path, args, expected):
    (tmp_path / "pixi.cmd").write_text("@echo %*\n")
    run = subprocess.run(["cmd", "/c", str(PREBUILT / "lucy.cmd"), *args], capture_output=True, text=True, check=True,
                         env={**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"})
    assert run.stdout.strip() == expected


def test_the_package_holds_the_files_its_units_run(tmp_path):
    catalog = module_selection.catalog()
    modules = module_selection.resolve(build_workspace.picks(catalog), catalog)
    build_workspace.install_unit_files(tmp_path, modules, catalog)
    for module in (m for m in catalog["modules"] if m["id"] in modules):
        manifest = (tmp_path / module["path"] / "module.toml").read_text(encoding="utf-8")
        for unit in tomllib.loads(manifest).get("units", {}).values():
            for word in unit.get("exec", []):
                if word.startswith("%w/modules") and "%1" not in word:
                    assert (tmp_path / word.removeprefix("%w/")).is_file(), word
    assert (tmp_path / "modules/robots/so_arm101_urdf/config/control.launch.yaml").is_file()
    assert (tmp_path / "modules/backends/hardware/udev/99-lucy-usb-serial.rules").is_file()
    assert not (tmp_path / "modules/backends/hardware/firmwares/host/Cargo.toml").exists()
    usb_access = tmp_path / "modules/backends/hardware/scripts/firmware_usb_access.py"
    show = f"import runpy; print(runpy.run_path({str(usb_access)!r})['ALLOW_USB'])"
    assert subprocess.run([sys.executable, "-c", show], check=True, capture_output=True, text=True).stdout == "lucy allow-usb\n"


@pytest.mark.parametrize("found, code, blocked", [("/dev/ttyACM0", 1, True), ("", 0, False), ("", 1, False)])
def test_a_blocked_usb_port_says_what_to_run(tmp_path, monkeypatch, capsys, found, code, blocked):
    script = tmp_path / "modules/backends/hardware/scripts/firmware_usb_access.py"
    script.parent.mkdir(parents=True)
    script.write_text(f"print({found!r}); raise SystemExit({code})")
    monkeypatch.setenv("LUCY_ROOT", str(tmp_path))
    monkeypatch.setenv("LUCY_WORKSPACE", str(tmp_path))
    monkeypatch.delitem(sys.modules, "lucy_hardware", raising=False)
    import lucy_hardware

    assert lucy_hardware.usb_is_blocked() is blocked
    assert ("lucy allow-usb" in capsys.readouterr().err) is blocked


def test_the_arm_runs_under_its_own_lucyd_that_outlives_a_closed_terminal(tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_ROOT", str(tmp_path))
    monkeypatch.setenv("LUCY_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("LUCYD_LISTEN", "127.0.0.1:7420")
    monkeypatch.setenv("LUCYD_ADDR", "127.0.0.1:7420")
    monkeypatch.delitem(sys.modules, "lucy_hardware", raising=False)
    import lucy_hardware

    class Daemon:
        def __init__(self, command, env, start_new_session):
            self.ports = env["LUCYD_LISTEN"], env["LUCYD_WS_LISTEN"]
            self.has_its_own_session = start_new_session
            daemons.append(self)

        def poll(self):
            return None

        def wait(self):
            return 0

    def run(command, **_):
        assert lucy_hardware.RUNNING.is_file(), "started before this lucyd wrote its address"
        assert "LUCYD_ADDR" not in os.environ, "started by another lucyd"
        return subprocess.CompletedProcess(command, 0)

    def sleep(_):
        lucy_hardware.RUNNING.parent.mkdir(parents=True, exist_ok=True)
        lucy_hardware.RUNNING.touch()

    daemons = []
    monkeypatch.setattr(lucy_hardware, "usb_is_blocked", lambda: False)
    monkeypatch.setattr(lucy_hardware, "panel_port_is_taken", lambda: False)
    monkeypatch.setattr(lucy_hardware.signal, "signal", lambda *_: None)
    monkeypatch.setattr(lucy_hardware.subprocess, "Popen", Daemon)
    monkeypatch.setattr(lucy_hardware.subprocess, "run", run)
    monkeypatch.setattr(lucy_hardware.time, "sleep", sleep)
    assert lucy_hardware.main() == 0
    assert daemons[0].ports == ("127.0.0.1:0", "127.0.0.1:0")
    assert daemons[0].has_its_own_session


@pytest.mark.parametrize("wrote_its_address, stops", [(True, [["lucyctl", "shutdown"]]), (False, ["terminate"])])
def test_an_arm_that_cannot_start_stops_only_its_own_lucyd(tmp_path, monkeypatch, wrote_its_address, stops):
    monkeypatch.setenv("LUCY_ROOT", str(tmp_path))
    monkeypatch.setenv("LUCY_WORKSPACE", str(tmp_path))
    monkeypatch.delitem(sys.modules, "lucy_hardware", raising=False)
    import lucy_hardware

    commands = []

    class Daemon:
        def __init__(self, *_, **__):
            if wrote_its_address:
                lucy_hardware.RUNNING.parent.mkdir(parents=True)
                lucy_hardware.RUNNING.touch()

        poll = wait = lambda self: None

        def terminate(self):
            commands.append("terminate")

    def run(command, **_):
        commands.append(command)
        return subprocess.CompletedProcess(command, 1)

    monkeypatch.setattr(sys, "argv", ["lucy_hardware"])
    monkeypatch.setattr(lucy_hardware, "usb_is_blocked", lambda: False)
    monkeypatch.setattr(lucy_hardware, "panel_port_is_taken", lambda: False)
    monkeypatch.setattr(lucy_hardware.signal, "signal", lambda *_: None)
    monkeypatch.setattr(lucy_hardware.subprocess, "Popen", Daemon)
    monkeypatch.setattr(lucy_hardware.subprocess, "run", run)
    monkeypatch.setattr(lucy_hardware.time, "sleep", lambda _: None)
    assert lucy_hardware.main() == 1
    assert [command for command in commands if command != lucy_hardware.START] == stops


@pytest.mark.parametrize("lucyd_answers", [True, False])
def test_a_second_start_never_reaches_the_arm_of_the_first(tmp_path, monkeypatch, capsys, lucyd_answers):
    monkeypatch.setenv("LUCY_ROOT", str(tmp_path))
    monkeypatch.setenv("LUCY_WORKSPACE", str(tmp_path))
    monkeypatch.delitem(sys.modules, "lucy_hardware", raising=False)
    import lucy_hardware

    commands = []

    def run(command, **_):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0 if lucyd_answers else 1)

    lucy_hardware.RUNNING.parent.mkdir(parents=True)
    lucy_hardware.RUNNING.touch()
    monkeypatch.setattr(sys, "argv", ["lucy_hardware"])
    monkeypatch.setattr(lucy_hardware.subprocess, "run", run)
    monkeypatch.setattr(lucy_hardware, "usb_is_blocked", lambda: True)
    assert lucy_hardware.main() == 1
    assert commands == [["lucyctl", "status"]]
    assert ("already runs the arm" in capsys.readouterr().err) is lucyd_answers


@pytest.mark.parametrize("address", ["127.0.0.1", "0.0.0.0"])
def test_a_panel_port_already_used_says_how_to_change_it(tmp_path, monkeypatch, capsys, address):
    monkeypatch.setenv("LUCY_ROOT", str(tmp_path))
    monkeypatch.setenv("LUCY_WORKSPACE", str(tmp_path))
    monkeypatch.delitem(sys.modules, "lucy_hardware", raising=False)
    import lucy_hardware

    with socket.create_server((address, 0)) as other_lucy:
        monkeypatch.setattr(lucy_hardware, "PORT", other_lucy.getsockname()[1])
        assert lucy_hardware.panel_port_is_taken()
        monkeypatch.setattr(sys, "argv", ["lucy_hardware", "--check-port"])
        assert lucy_hardware.main() == 1
        assert f"PORT_CONTROL_PANEL={lucy_hardware.PORT + 1} PORT_API=9181 ROS_DOMAIN_ID=1" in capsys.readouterr().err
    assert lucy_hardware.main() == 0
