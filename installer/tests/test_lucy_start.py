"""Starting Lucy, compiled or with its packages: lucyd, the panel, then the TUI."""

import contextlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

INSTALLER = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-ins for lucyd and lucyctl")

# Opens the panel once asked to, then runs until it is stopped.
LUCYD = """import os, pathlib, signal, socket, sys, time
if sys.argv[1] == 'check':
    if os.environ.get('BROKEN'): sys.exit('my_wave: unknown field exce')
    sys.exit()
run = pathlib.Path('.lucy/run')
run.mkdir(parents=True, exist_ok=True)
assert (os.environ['LUCYD_LISTEN'], os.environ['LUCYD_WS_LISTEN']) == ('127.0.0.1:0', '127.0.0.1:0')
lucyd = socket.create_server(('127.0.0.1', 0))
(run / 'pid').write_text(str(os.getpid()))
(run / 'lucyd.addr').write_text('127.0.0.1:%d' % lucyd.getsockname()[1])
while not (run / 'panel').exists():
    time.sleep(0.05)
panel = socket.socket()
panel.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
panel.bind(('127.0.0.1', int(os.environ['VITE_PORT'])))
panel.listen()
signal.pause()
"""
LUCYCTL = """import os, pathlib, sys
run = pathlib.Path('.lucy/run')
assert 'LUCYD_ADDR' not in os.environ
with open('calls', 'a') as calls: print(*sys.argv[1:], file=calls)
if sys.argv[1] == 'shutdown':
    os.kill(int((run / 'pid').read_text()), 15)
elif sys.argv[1] == 'start':
    if os.environ.get('NO_PANEL'): sys.exit(1)
    (run / 'panel').touch()
"""
TUI = """import os, subprocess
print('TUI for', os.environ['LUCY_PANEL_URL'], 'browser', os.environ.get('LUCY_NO_OPEN', 'opens'),
      'network [%s]' % os.environ['LUCY_PANEL_NETWORK_URLS'])
if os.environ['KEY'] == 'Q':
    subprocess.run(['lucyctl', 'shutdown'])
raise SystemExit(3)
"""
CARGO = """import os, sys
if sys.argv[1] == 'run':
    program = sys.argv[sys.argv.index('--bin') + 1]
    os.execvp(program, [program, *sys.argv[sys.argv.index('--') + 1:]])
"""


@pytest.fixture(params=["compiled", "packages"])
def lucy(request, tmp_path):
    root = tmp_path / "lucy"
    for name in ("installer", "launcher"):
        shutil.copytree(INSTALLER.parent / name, root / name, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    (root / ".lucy").mkdir()
    (root / "installer" / "modules.json").write_text(json.dumps({"modules": [
        {"id": name, "module_type": kind, "path": f"modules/{name}", "requires": []}
        for name, kind in (("core", "core"), ("emulator", "backend"), ("so_arm101_urdf", "robot"), ("inmoov_urdf", "robot"))],
        "profiles": {"default": ["emulator", "so_arm101_urdf"]}}))
    (root / ".lucy" / "installed.json").write_text(json.dumps({"modules": ["core", "emulator", "so_arm101_urdf"]}))
    for name in ("core", "emulator", "so_arm101_urdf"):
        (root / "modules" / name).mkdir(parents=True)
        (root / "modules" / name / "module.toml").touch()
    if request.param == "packages":
        (root / ".lucy" / "packages").mkdir()
    programs = tmp_path / "bin"
    programs.mkdir()
    for name, code in {"lucyd": LUCYD, "lucyctl": LUCYCTL, "lucy-tui": TUI, "cargo": CARGO}.items():
        (programs / name).write_text(f"#!{sys.executable}\n{code}")
        (programs / name).chmod(0o755)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = {**os.environ, "PORT_CONTROL_PANEL": str(port),
           "LUCYD_ADDR": "127.0.0.1:1", "LUCYD_LISTEN": "0.0.0.0:7420", "KEY": "D",
           "PATH": f"{programs}{os.pathsep}{os.environ['PATH']}"}
    env.pop("LUCY_NO_OPEN", None)

    class Lucy:
        calls, script = root / "calls", "lucy_start.py"

        def popen(self, *args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, start_new_session=False, **settings):
            return subprocess.Popen([sys.executable, root / "installer" / self.script, *args], env=env | settings,
                                    text=True, stdin=stdin, stdout=stdout, stderr=subprocess.PIPE,
                                    start_new_session=start_new_session)

        def __call__(self, *args, **settings):
            started = self.popen(*args, **settings)
            out, errors = started.communicate(timeout=30)
            return started.returncode, out, errors

        def in_terminal(self, *args, **settings):
            ours, terminal = os.openpty()
            code = self.popen(*args, stdin=terminal, stdout=terminal, **settings).wait(timeout=30)
            os.set_blocking(ours, False)  # Nothing to read is a failed test, not an endless one.
            shown = os.read(ours, 4096).decode()
            os.close(ours)
            os.close(terminal)
            return code, shown

        def runs(self):
            with socket.socket() as panel:
                return panel.connect_ex(("127.0.0.1", port)) == 0

        def stops(self):
            deadline = time.monotonic() + 5
            while self.runs() and time.monotonic() < deadline:
                time.sleep(0.05)
            return not self.runs()

    Lucy.port = port
    yield Lucy()
    pid = root / ".lucy" / "run" / "pid"
    if pid.is_file():
        try:
            os.kill(int(pid.read_text()), signal.SIGTERM)
        except ProcessLookupError:
            pass


PANEL = "start control_panel.session --wait"


ARM = "start lucy.emulator@so_arm101_urdf"


@pytest.mark.parametrize("lucy", ["packages"], indirect=True)
def test_the_install_starts_lucy_once_on_a_port_of_its_own_and_stops_it(lucy):
    lucy.script = "prebuilt/warm_up.py"
    code, _, errors = lucy()
    assert code == 0, errors
    assert lucy.calls.read_text().splitlines() == [PANEL, f"{ARM} --wait", "shutdown"] and not lucy.runs()
    assert not (lucy.calls.parent / ".lucy" / "run" / "panel.port").exists()


@pytest.mark.parametrize("lucy", ["packages"], indirect=True)
@pytest.mark.parametrize("added", ["by its name", "by the user"])
def test_the_install_never_starts_what_was_added_which_may_open_a_device(lucy, added):
    state = lucy.calls.parent / ".lucy" / "installed.json"
    module = {"id": "my_wave", "module_type": "addon", "path": "modules/my_wave", "requires": [], "user": True}
    state.write_text(json.dumps({"modules": ["core", "emulator", "so_arm101_urdf", "inmoov_urdf" if added == "by its name" else "my_wave"],
                                 "user": [module] if added == "by the user" else []}))
    lucy.script = "prebuilt/warm_up.py"
    code, out, errors = lucy()
    assert code == 0 and not out, errors
    assert not lucy.calls.exists()


@pytest.mark.parametrize("lucy", ["packages"], indirect=True)
def test_lucy_exe_holds_lucyd_and_picks_its_address(lucy):
    address = "127.0.0.1:0"
    lucyd = lucy.popen("--lucyd", LUCYD_LISTEN=address, LUCYD_WS_LISTEN=address)
    pid = lucy.calls.parent / ".lucy" / "run" / "pid"
    deadline = time.monotonic() + 10
    while not (pid.is_file() and pid.read_text()) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert lucyd.poll() is None and not lucy.calls.exists()
    os.kill(int(pid.read_text()), signal.SIGTERM)
    assert lucyd.wait(timeout=10) != 0


def test_without_a_terminal_lucy_gives_it_back_and_keeps_running(lucy):
    code, out, errors = lucy()
    assert code == 0, errors
    assert f"http://localhost:{lucy.port}" in out and "lucy stop" in out and lucy.runs()
    assert lucy.calls.read_text().splitlines() == [PANEL, ARM]


@pytest.mark.parametrize("modules, robots, last, terminal, starts", [
    (["emulator", "so_arm101_urdf"], [], False, True, True),
    (["emulator", "so_arm101_urdf"], [], True, True, False),
    (["emulator", "so_arm101_urdf"], [], True, False, True),
    (["emulator", "so_arm101_urdf"], [{"units": []}], False, False, False),
    (["emulator", "inmoov_urdf"], [], False, False, False),
])
def test_the_simulated_arm_starts_unless_another_robot_does(lucy, modules, robots, last, terminal, starts):
    """The TUI starts the last robot again, or says how when it is a real one."""
    state = lucy.calls.parent / ".lucy"
    (state / "run").mkdir()
    (state / "installed.json").write_text(json.dumps({"modules": modules}))
    (state / "run" / "instances.json").write_text(json.dumps(robots))
    if last:
        (state / "tui.json").touch()
    lucy.in_terminal() if terminal else lucy()
    assert (ARM in lucy.calls.read_text().splitlines()) == starts


def test_a_second_lucy_joins_the_first_on_its_port(lucy):
    lucy()
    code, out, _ = lucy(PORT_CONTROL_PANEL="1")
    assert code == 0 and f"http://localhost:{lucy.port}" in out
    assert lucy.calls.read_text().splitlines() == [PANEL, ARM, "reload", PANEL, ARM]


@pytest.mark.parametrize("key", ["Q", "D"])
def test_in_a_terminal_lucy_is_the_tui(lucy, key):
    code, shown = lucy.in_terminal(KEY=key)
    assert code == 3 and f"TUI for http://localhost:{lucy.port} browser opens" in shown
    assert ("keep running in the background" in shown) == (key == "D")
    assert lucy.runs() if key == "D" else lucy.stops()


def test_a_broken_module_is_read_before_the_tui_covers_it(lucy):
    assert "Press Enter" not in lucy.in_terminal()[1]
    code, out, errors = lucy(BROKEN="1")
    assert code == 0 and "unknown field exce" in errors and "Press Enter" not in out
    ours, terminal = os.openpty()
    started = lucy.popen(stdin=terminal, stdout=terminal, BROKEN="1")
    os.set_blocking(ours, False)
    shown, deadline = "", time.monotonic() + 20
    while "Press Enter" not in shown and time.monotonic() < deadline:
        time.sleep(0.05)
        with contextlib.suppress(BlockingIOError):
            shown += os.read(ours, 4096).decode()
    assert "Press Enter" in shown and "TUI" not in shown and started.poll() is None
    os.write(ours, b"\n")
    assert started.wait(timeout=30) == 3


def test_the_browser_is_not_opened_again(lucy):
    lucy()
    assert "browser 1" in lucy.in_terminal()[1]


def test_a_panel_closed_to_the_network_shows_no_address_of_it(lucy):
    assert "network []" in lucy.in_terminal()[1]


def test_panel_and_tui_are_started_alone(lucy):
    assert "TUI" not in lucy.in_terminal("--panel")[1] and lucy.runs()
    assert "TUI" in lucy.in_terminal("--tui")[1]
    assert lucy.calls.read_text().splitlines() == [PANEL, "reload"]


def test_a_panel_that_does_not_start_still_opens_the_tui(lucy):
    assert "TUI" in lucy.in_terminal(NO_PANEL="1")[1]
    code, _, errors = lucy(NO_PANEL="1")
    assert code == 1 and "did not start" in errors and "control_panel.dev.log" in errors


@pytest.mark.parametrize("address, is_open", [("127.0.0.1", True), ("0.0.0.0", True), ("0.0.0.0", False)])
def test_lucy_does_not_open_the_panel_of_another_program(lucy, address, is_open):
    with socket.socket() as other:
        other.bind((address, lucy.port))
        if is_open:
            other.listen()
        code, _, errors = lucy()
    assert code == 1 and f"Port {lucy.port} is already used" in errors


def test_a_lucyd_that_stops_at_once_shows_its_log(lucy):
    lucyd = Path(shutil.which("lucyd", path=str(Path(lucy.calls).parents[1] / "bin")))
    lucyd.write_text("#!/bin/sh\necho the catalog is broken\nexit 1\n")
    code, _, errors = lucy()
    assert code == 1 and "the catalog is broken" in errors


def test_lucy_dev_stops_the_lucy_it_started_and_leaves_one_that_ran(lucy):
    for ran_before in (False, True):
        if ran_before:
            lucy()
        lucy.calls.write_text("")
        lucy.script = "lucy_dev.py"
        dev = lucy.popen()
        assert any("Ctrl-C ends developer mode" in line for line in iter(dev.stdout.readline, ""))
        assert lucy.runs() and (ARM in lucy.calls.read_text().splitlines()) != ran_before
        dev.terminate()
        assert dev.wait(timeout=20) == 0
        assert lucy.runs() if ran_before else lucy.stops()
        lucy.script = "lucy_start.py"
        (lucy.calls.parent / ".lucy" / "run" / "panel").unlink()


def test_ctrl_c_in_lucy_dev_stops_the_lucy_it_started(lucy):
    """A terminal sends Ctrl-C to lucy and to all it runs."""
    folder = lucy.calls.parents[1]
    pixi = folder / "bin" / "pixi"
    pixi.write_text(f"#!{sys.executable}\nimport os, sys\nos.execv(sys.executable, sys.argv[sys.argv.index('python'):])\n")
    pixi.chmod(0o755)
    lucy.script = "lucy_cli.py"
    dev = lucy.popen("dev", HOME=str(folder), LUCY_PIXI_ENV="default", start_new_session=True)
    assert any("Ctrl-C ends developer mode" in line for line in iter(dev.stdout.readline, ""))
    os.killpg(dev.pid, signal.SIGINT)
    _, errors = dev.communicate(timeout=20)
    assert lucy.stops() and "shutdown" in lucy.calls.read_text().splitlines()
    assert "Traceback" not in errors
