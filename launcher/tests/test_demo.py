import os
import socket
import subprocess
import sys
import time

import pytest

from launcher import demo

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="lucy demo is Linux and macOS only")


@pytest.fixture
def started(monkeypatch):
    calls = []
    monkeypatch.setattr(demo, "load_workspace_env", lambda: None)
    monkeypatch.setattr(demo, "other_instance_claims", dict)
    monkeypatch.setattr(demo, "_iter_processes", lambda: [])
    monkeypatch.setattr(demo, "start", lambda *call: calls.append(call))
    return calls


def test_the_robot_runs_on_the_emulator_and_the_panel_on_the_chosen_port():
    commands = demo.commands("minimal", 4004)
    assert commands["robot"] == ["pixi", "run", "-e", "minimal", "core", "backend:=emulator"]
    assert commands["panel"] == ["pixi", "run", "-e", "minimal", "panel-prod", "--port", "4004", "--strictPort"]


def test_a_running_stack_is_reported_and_nothing_starts(started, monkeypatch):
    stack = f"{demo.REPO_ROOT}/.pixi/envs/default/bin/ros2 launch lucy_bringup lucy.launch.py"
    monkeypatch.setattr(demo, "_iter_processes", lambda: [(4242, stack)])
    with pytest.raises(demo.DemoError, match="4242"):
        demo.run("minimal")
    assert not started


def test_an_open_control_center_is_reported_and_nothing_starts(started, monkeypatch):
    monkeypatch.setattr(demo, "other_instance_claims", lambda: {0: ["lucy_ws_0"]})
    with pytest.raises(demo.DemoError, match="lucy_ws_0"):
        demo.run("minimal")
    assert not started


@pytest.mark.parametrize("variable", ["PORT_CONTROL_PANEL", "PORT_ROSBRIDGE"])
def test_a_taken_port_is_reported_and_nothing_starts(started, monkeypatch, variable):
    with socket.create_server(("127.0.0.1", 0)) as free:
        free_port = free.getsockname()[1]
    with socket.create_server(("127.0.0.1", 0)) as taken:
        taken_port = taken.getsockname()[1]
        for name in ("PORT_CONTROL_PANEL", "PORT_ROSBRIDGE"):
            monkeypatch.setenv(name, str(taken_port if name == variable else free_port))
        with pytest.raises(demo.DemoError, match=f"port {taken_port} "):
            demo.run("minimal")
    assert not started


def test_a_process_that_stops_early_is_reported_with_its_log(monkeypatch, tmp_path):
    monkeypatch.setattr(demo, "STATE_DIR", tmp_path)
    robot = demo.start("robot", ["sh", "-c", "echo no controller; exit 3"], dict(os.environ))
    with pytest.raises(demo.DemoError, match="(?s)the robot stopped.*no controller"):
        demo.wait_until(lambda: False, {"robot": robot}, timeout_s=10)


def _alive(pid):
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(state) and not state.startswith("Z")


@pytest.mark.parametrize("on_ctrl_c", ["exit", ":"], ids=["clean_exit", "ignores_ctrl_c"])
def test_stop_leaves_no_child_behind(monkeypatch, tmp_path, on_ctrl_c):
    monkeypatch.setattr(demo, "STATE_DIR", tmp_path)
    child = f"trap {on_ctrl_c} INT; echo $$; while :; do sleep 0.1; done"
    process = demo.start("robot", ["sh", "-c", f"sh -c '{child}' & wait"], dict(os.environ))
    log = tmp_path / "robot.log"
    deadline = time.monotonic() + 10
    while not log.read_text().strip() and time.monotonic() < deadline:
        time.sleep(0.05)
    grandchild = int(log.read_text())
    demo.stop([process], timeout_s=1)
    assert process.returncode is not None and not _alive(grandchild)


def test_over_ssh_the_url_is_printed_instead_of_opening_a_browser(monkeypatch):
    monkeypatch.setenv("SSH_CONNECTION", "10.0.0.1 1 10.0.0.2 22")
    monkeypatch.setattr(demo, "open_link", lambda link: pytest.fail("opened a browser"))
    assert "http://localhost:4004" in demo.open_panel("http://localhost:4004")
