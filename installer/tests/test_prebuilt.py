"""The prebuilt Lucy needs what a clone needs: these files repeat it, so they must not drift."""

import hashlib
import os
import re
import shlex
import signal
import socket
import subprocess
import sys
import tarfile
import time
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
    installed = module_selection.resolve(module_selection.profile("default", catalog), catalog)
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
@pytest.mark.parametrize("args, expected", [([], "run --locked start"), (["allow-usb", "x"], "run --locked allow-usb x")])
def test_launcher_starts_lucy_unless_given_a_task(tmp_path, args, expected):
    fake = tmp_path / "pixi"
    fake.write_text('#!/bin/sh\necho "$@"\n')
    fake.chmod(0o755)
    run = subprocess.run([str(PREBUILT / "lucy"), *args], capture_output=True, text=True,
                         env={**os.environ, "PIXI_HOME": str(tmp_path), "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"}, check=True)
    assert run.stdout.strip() == expected


@pytest.mark.skipif(sys.platform != "win32", reason="the Windows launcher")
@pytest.mark.parametrize("args, expected", [([], "run --locked start"), (["hardware", "x"], "run --locked hardware x")])
def test_windows_launcher_starts_lucy_unless_given_a_task(tmp_path, args, expected):
    (tmp_path / "pixi.cmd").write_text("@echo %*\n")
    run = subprocess.run(["cmd", "/c", str(PREBUILT / "lucy.cmd"), *args], capture_output=True, text=True, check=True,
                         env={**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"})
    assert run.stdout.strip() == expected


def test_the_package_holds_the_files_its_units_run(tmp_path):
    catalog = module_selection.catalog()
    modules = module_selection.resolve(module_selection.profile("default", catalog), catalog)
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


def test_the_package_holds_what_its_commands_run(tmp_path):
    import build_workspace

    build_workspace.install_commands(tmp_path)
    tasks = tomllib.loads((PREBUILT / "workspace.toml").read_text(encoding="utf-8"))["tasks"]
    scripts = {name: tmp_path / shlex.split(tasks[name]["cmd"])[1].removeprefix("$LUCY_ROOT/") for name in ("start", "new", "dev")}
    folders = dict.fromkeys(("LUCY_WORKSPACE", "LUCY_ROOT", "LUCY_PANEL_DIR", "PIXI_PROJECT_ROOT"), str(tmp_path))
    imports = "import runpy, sys; sys.path.insert(0, sys.argv[1].rpartition('/')[0]); runpy.run_path(sys.argv[1])"
    for script in scripts.values():
        subprocess.run([sys.executable, "-c", imports, script.as_posix()], env={**os.environ, **folders}, check=True)


@pytest.mark.parametrize("name", ["start", "new", "dev", "allow-usb"])
def test_a_command_runs_from_a_folder_with_a_space(tmp_path, name):
    command = tomllib.loads((PREBUILT / "workspace.toml").read_text(encoding="utf-8"))["tasks"][name]["cmd"]
    folder = tmp_path / "My Robots"
    script = folder / re.search(r"\$LUCY_ROOT/([\w/]+\.py)", command)[1]
    script.parent.mkdir(parents=True)
    script.write_text("import sys; print('ran', sys.argv[1:])")
    (folder / "pixi.toml").write_text(
        '[workspace]\nname = "lucy"\nchannels = []\nplatforms = ["linux-64", "linux-aarch64", "osx-64", "osx-arm64", "win-64"]\n'
        f"[tasks]\n{name} = {{ cmd = '{command}' }}\n")
    ran = subprocess.run(["pixi", "run", "--manifest-path", str(folder / "pixi.toml"), name, "my_arm"],
                         env={**os.environ, "LUCY_ROOT": str(folder)}, capture_output=True, text=True)
    assert "ran ['my_arm']" in ran.stdout, ran.stderr


def test_the_package_holds_the_sources_of_its_panel(tmp_path):
    import build_workspace

    catalog = module_selection.catalog()
    build_workspace.install_panel_sources(tmp_path, ["poses", "cli"], catalog)
    assert (tmp_path / "control_panel" / "src" / "main.tsx").is_file()
    assert (tmp_path / "modules" / "addons" / "poses" / "panel" / "index.tsx").is_file()
    # What the panel imports from outside src/ goes with it.
    for source in (tmp_path / "control_panel" / "src").rglob("*.tsx"):
        for path in re.findall(r"from '([./]+/docs/[^'?]+)", source.read_text(encoding="utf-8")):
            assert (source.parent / path).is_file(), f"{source}: {path}"


def test_a_panel_built_again_with_an_addon_still_offers_no_module_to_add():
    assert "\nexport VITE_CAN_ADD_MODULES=false\n" in (PREBUILT / "activate.sh").read_text(encoding="utf-8")
    assert '\n@set "VITE_CAN_ADD_MODULES=false"\n' in (PREBUILT / "activate.bat").read_text(encoding="utf-8")


def test_an_installed_lucy_builds_its_panel_with_the_tools_of_a_clone():
    clone = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))["dependencies"]
    installed = tomllib.loads((PREBUILT / "workspace.toml").read_text(encoding="utf-8"))
    tools = installed["feature"]["panel"]["dependencies"]
    assert tools and tools == {name: clone[name] for name in tools}
    assert installed["environments"]["panel"] == {"features": ["panel"], "no-default-feature": True}


PANEL = """import os, socket
panel = socket.socket()
panel.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
panel.bind(("127.0.0.1", int(os.environ["PORT_CONTROL_PANEL"])))
panel.listen()
"""


@pytest.fixture
def installed(tmp_path):
    """An installed Lucy whose lucyd opens the panel's port, then runs until it is stopped."""
    run = tmp_path / ".lucy" / "run"
    run.mkdir(parents=True)
    (tmp_path / "installer").mkdir()
    for name in ("installer/modules.json", ".lucy/installed.json"):
        (tmp_path / name).write_text('{"modules": []}')
    lucyd = f"{PANEL}import pathlib, signal\npathlib.Path({str(run)!r}, 'lucyd.addr').write_text(str(os.getpid()))\nsignal.pause()\n"
    lucyctl = f"""import os, pathlib, sys
assert 'LUCYD_ADDR' not in os.environ
if sys.argv[1] == 'shutdown':
    os.kill(int(pathlib.Path({str(run)!r}, 'lucyd.addr').read_text()), 15)
else:
    with open({str(tmp_path / 'started')!r}, 'a') as log: print(sys.argv[2] if sys.argv[1] == 'start' else sys.argv[1], file=log)
"""
    tui = """import os, subprocess
print('TUI for', os.environ['LUCY_PANEL_URL'], os.environ.get('LUCY_PANEL_NETWORK_URLS'))
if os.environ['KEY'] == 'Q':
    subprocess.run(['lucyctl', 'shutdown'])
"""
    for name, code in {"lucyd": lucyd, "lucyctl": lucyctl, "lucy-tui": tui}.items():
        (tmp_path / name).write_text(f"#!{sys.executable}\n{code}")
        (tmp_path / name).chmod(0o755)
    (tmp_path / "network_ips.py").write_text("print('10.0.0.5 100.85.90.5')")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    folders = dict.fromkeys(("LUCY_WORKSPACE", "LUCY_ROOT", "LUCY_PANEL_DIR", "PIXI_PROJECT_ROOT"), str(tmp_path))
    env = {**os.environ, **folders, "PORT_CONTROL_PANEL": str(port), "LUCYD_ADDR": "127.0.0.1:1",
           "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"}

    def start(*args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, **settings):
        return subprocess.Popen([sys.executable, PREBUILT / "lucy_start.py", *args], env=env | settings, text=True,
                                stdin=stdin, stdout=stdout, stderr=subprocess.PIPE)

    return start, port


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-ins for lucyd and lucyctl")
def test_a_second_lucy_joins_the_first_on_its_port_and_starts_a_robot_only_when_none_runs(installed, tmp_path):
    start, port = installed
    first = start()
    lines = iter(first.stdout.readline, "")
    assert any(f"http://localhost:{port}" in line for line in lines)
    log = tmp_path / "started"
    both = ["control_panel.session", "lucy.emulator@so_arm101_urdf"]
    assert log.read_text().split() == both
    joined = ["control_panel.session", "reload"]
    for robots, started in (('[{"instance": "so_arm101_urdf"}]', joined), ("[]", [*joined, both[1]])):
        (tmp_path / ".lucy" / "run" / "instances.json").write_text(robots)
        log.unlink()
        second = start(PORT_CONTROL_PANEL="1")
        assert f"http://localhost:{port}" in second.communicate(timeout=10)[0] and second.returncode == 0
        assert log.read_text().split() == started
    assert first.poll() is None
    first.terminate()
    first.communicate(timeout=10)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-ins for lucyd and lucyctl")
def test_closing_the_terminal_stops_lucyd(installed):
    start, port = installed
    lucy = start()
    assert any(f"http://localhost:{port}" in line for line in iter(lucy.stdout.readline, ""))
    lucy.send_signal(signal.SIGHUP)
    lucy.communicate(timeout=10)
    with socket.socket() as panel:
        assert panel.connect_ex(("127.0.0.1", port)) != 0


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-ins for lucyd and lucyctl")
@pytest.mark.parametrize("address, is_open", [("127.0.0.1", True), ("0.0.0.0", True), ("0.0.0.0", False)])
def test_lucy_does_not_open_the_panel_of_another_program(installed, address, is_open):
    start, port = installed
    with socket.socket() as other:
        other.bind((address, port))
        if is_open:
            other.listen()
        lucy = start()
        assert f"Port {port} is already used" in lucy.communicate(timeout=10)[1]
    assert lucy.returncode == 1


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-ins for lucyd and lucyctl")
@pytest.mark.parametrize("key, has_last_robot", [("Q", False), ("D", True)])
def test_in_a_terminal_lucy_is_the_tui_which_starts_the_last_robot_itself(installed, tmp_path, key, has_last_robot):
    start, port = installed
    if has_last_robot:
        (tmp_path / ".lucy" / "tui.json").touch()
    ours, terminal = os.openpty()
    lucy = start(stdin=terminal, stdout=terminal, KEY=key)
    assert lucy.wait(timeout=20) == 0
    shown = os.read(ours, 4096).decode()
    assert f"TUI for http://localhost:{port} http://10.0.0.5:{port} http://100.85.90.5:{port}" in shown
    assert ("keep running in the background" in shown) == (key == "D")
    os.close(ours)
    os.close(terminal)
    robot = [] if has_last_robot else ["lucy.emulator@so_arm101_urdf"]
    assert (tmp_path / "started").read_text().split() == ["control_panel.session", *robot]
    with socket.socket() as panel:
        assert (panel.connect_ex(("127.0.0.1", port)) == 0) == (key == "D")
    if key == "D":
        os.kill(int((tmp_path / ".lucy" / "run" / "lucyd.addr").read_text()), signal.SIGTERM)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-ins for lucyd and lucyctl")
def test_lucy_dev_starts_a_robot_and_keeps_its_terminal_without_the_tui(installed, tmp_path):
    start, _ = installed
    (tmp_path / ".lucy" / "tui.json").touch()
    ours, terminal = os.openpty()
    lucy = start("--dev", stdin=terminal, stdout=terminal, KEY="Q")
    log, deadline = tmp_path / "started", time.monotonic() + 10
    while time.monotonic() < deadline and not (log.is_file() and "so_arm101" in log.read_text()):
        time.sleep(0.1)
    assert "so_arm101" in log.read_text()
    with pytest.raises(subprocess.TimeoutExpired):
        lucy.wait(timeout=1)
    lucy.terminate()
    lucy.communicate(timeout=10)
    os.write(terminal, b"end")
    assert os.read(ours, 4096) == b"end"
    os.close(ours)
    os.close(terminal)


@pytest.fixture
def lucy_start(tmp_path, monkeypatch):
    for name in ("LUCY_WORKSPACE", "LUCY_ROOT", "LUCY_PANEL_DIR", "PIXI_PROJECT_ROOT"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["lucy_start"])
    for name in ("lucy_start", "running_lucy", "user_modules", "panel_build"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    import lucy_start

    return lucy_start


def test_a_new_lucy_forgets_the_port_of_the_last_one(lucy_start, monkeypatch):
    """lucy dev reads it as soon as lucyd answers."""
    lucy_start.PANEL_PORT.parent.mkdir(parents=True)
    lucy_start.PANEL_PORT.write_text("4005")
    kept = []

    def start_lucyd(*_, **__):
        kept.append(lucy_start.PANEL_PORT.is_file())
        raise InterruptedError

    monkeypatch.setattr(lucy_start.user_modules, "load", lambda: None)
    monkeypatch.setattr(lucy_start.panel_build, "build", lambda: None)
    monkeypatch.setattr(lucy_start, "port_is_taken", lambda: False)
    monkeypatch.setattr(lucy_start.subprocess, "run", lambda *_, **__: None)
    monkeypatch.setattr(lucy_start.subprocess, "Popen", start_lucyd)
    with pytest.raises(InterruptedError):
        lucy_start.main()
    assert kept == [False]


def test_a_lucyd_that_does_not_answer_is_stopped_directly_and_listens_only_on_this_machine(lucy_start, monkeypatch):
    monkeypatch.setenv("LUCYD_LISTEN", "0.0.0.0:7420")

    stopped = []

    class Daemon:
        def __init__(self, *_, env, **__):
            assert env["LUCYD_LISTEN"] == "127.0.0.1:0"

        poll = wait = lambda self: None

        def terminate(self):
            stopped.append("this lucyd")

    monkeypatch.setattr(lucy_start.user_modules, "load", lambda: None)
    monkeypatch.setattr(lucy_start.panel_build, "build", lambda: True)
    monkeypatch.setattr(lucy_start, "port_is_taken", lambda: False)
    monkeypatch.setattr(lucy_start, "wait_for", lambda *_: False)
    monkeypatch.setattr(lucy_start.signal, "signal", lambda *_: None)
    monkeypatch.setattr(lucy_start.subprocess, "Popen", Daemon)
    monkeypatch.setattr(lucy_start.subprocess, "run", lambda command, **_: stopped.append(command))
    assert lucy_start.main() == 1
    assert stopped[-1] == "this lucyd"
    assert ["lucyctl", "shutdown"] not in stopped

    def hang(command, timeout, **_):
        raise subprocess.TimeoutExpired(command, timeout)

    lucy_start.RUNNING.parent.mkdir(parents=True)
    lucy_start.RUNNING.touch()
    monkeypatch.setattr(lucy_start.subprocess, "run", hang)
    assert not lucy_start.start_panel()


def test_the_packaged_panel_keeps_the_units_of_a_clone():
    clone, packaged = (tomllib.loads(path.read_text(encoding="utf-8")) for path in (
        ROOT / "control_panel" / "module.toml", PREBUILT / "control_panel.toml"))
    clone["units"]["dev"] |= {key: packaged["units"]["dev"][key] for key in ("description", "exec")}
    clone["units"]["dev"].pop("restart_on", None)  # Vite reads the addons when it starts, a built panel does not.
    assert packaged == clone
