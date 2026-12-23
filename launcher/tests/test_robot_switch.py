import os
import sys
from types import SimpleNamespace

import pytest

from launcher import tui
from launcher import __main__ as entry
from launcher.constants import REPO_ROOT
from launcher.robot_switch import (
    request_restart,
    take_backend_request,
    take_restart_request,
    take_robot_request,
    take_stop_request,
)
from sections_support import Poller, Screen, state  # noqa: F401


class FakeState:
    def __init__(self):
        self.robots = [
            SimpleNamespace(name="Robot: InMoov", requires_pkg="inmoov_urdf", selected=True),
            SimpleNamespace(name="Robot: SO-ARM101", requires_pkg="so_arm101_urdf", selected=False),
        ]

    def _robot_packages(self):
        return self.robots

    def _enable_with_deps(self, pkg):
        for robot in self.robots:
            robot.selected = robot is pkg


def test_panel_request_ticks_the_robot_and_is_consumed(tmp_path, monkeypatch):
    request = tmp_path / "select"
    monkeypatch.setenv("LUCY_SELECT_ROBOT_FILE", str(request))
    state = FakeState()
    request.write_text("so_arm101_urdf")
    assert take_robot_request(state).name == "Robot: SO-ARM101"
    assert [r.selected for r in state.robots] == [False, True]
    assert not request.exists()


def test_no_request_unknown_or_current_robot_changes_nothing(tmp_path, monkeypatch):
    request = tmp_path / "select"
    monkeypatch.setenv("LUCY_SELECT_ROBOT_FILE", str(request))
    state = FakeState()
    assert take_robot_request(state) is None
    for robot in ("thais_urdf", "inmoov_urdf"):
        request.write_text(robot)
        assert take_robot_request(state) is None
    assert [r.selected for r in state.robots] == [True, False]


def test_a_robot_request_left_by_an_earlier_launch_is_dropped(tmp_path, monkeypatch):
    request = tmp_path / "select"
    monkeypatch.setenv("LUCY_SELECT_ROBOT_FILE", str(request))
    state = FakeState()
    request.write_text("so_arm101_urdf")
    os.utime(request, (0, 0))
    assert take_robot_request(state) is None
    assert not request.exists()
    assert [r.selected for r in state.robots] == [True, False]


class FakeBackends:
    def __init__(self):
        self.packages = [
            SimpleNamespace(id="emulator", name="Emulator", choice="backend", selected=True),
            SimpleNamespace(id="hardware", name="Hardware", choice="backend", selected=False),
            SimpleNamespace(id="rviz", name="RViz", choice=None, selected=False),
        ]

    def _enable_with_deps(self, pkg):
        for p in self.packages:
            if p.choice == "backend":
                p.selected = p is pkg

    def selected(self):
        return [p.id for p in self.packages if p.selected]


def test_panel_backend_request_ticks_the_backend_and_is_consumed(tmp_path, monkeypatch):
    request = tmp_path / "backend"
    monkeypatch.setenv("LUCY_SELECT_BACKEND_FILE", str(request))
    state = FakeBackends()
    request.write_text("hardware")
    assert take_backend_request(state).name == "Hardware"
    assert state.selected() == ["hardware"]
    assert not request.exists()


def test_unknown_current_or_non_backend_request_changes_nothing(tmp_path, monkeypatch):
    request = tmp_path / "backend"
    monkeypatch.setenv("LUCY_SELECT_BACKEND_FILE", str(request))
    state = FakeBackends()
    assert take_backend_request(state) is None
    for backend in ("gazebo", "emulator", "rviz"):
        request.write_text(backend)
        assert take_backend_request(state) is None
    assert state.selected() == ["emulator"]


def test_a_backend_request_left_while_no_launcher_ran_is_dropped(tmp_path, monkeypatch):
    request = tmp_path / "backend"
    monkeypatch.setenv("LUCY_SELECT_BACKEND_FILE", str(request))
    state = FakeBackends()
    request.write_text("hardware")
    old = request.stat().st_mtime - 60
    os.utime(request, (old, old))
    assert take_backend_request(state) is None
    assert state.selected() == ["emulator"]
    assert not request.exists()


def _running_lucy(state):
    for pkg_id in ("core", "control_panel"):
        state.get_by_id(pkg_id).selected = True
    return state


def test_a_fresh_panel_stop_is_taken_once(tmp_path, monkeypatch):
    request = tmp_path / "stop"
    monkeypatch.setenv("LUCY_STOP_FILE", str(request))
    request.write_text("stop")
    assert take_stop_request()
    assert not request.exists()
    assert not take_stop_request()


def test_a_stale_panel_stop_is_dropped(tmp_path, monkeypatch):
    request = tmp_path / "stop"
    monkeypatch.setenv("LUCY_STOP_FILE", str(request))
    request.write_text("stop")
    old = request.stat().st_mtime - 60
    os.utime(request, (old, old))
    assert not take_stop_request()
    assert not request.exists()


def test_a_panel_stop_quits_lucy_like_the_quit_key(state, tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_STOP_FILE", str(tmp_path / "stop"))
    monkeypatch.setattr(tui, "take_stop_request", take_stop_request)
    monkeypatch.setattr(tui, "save_selection", lambda *_a: None)
    (tmp_path / "stop").write_text("stop")
    screen = Screen(keys=[-1])
    result = tui._event_loop(screen, _running_lucy(state), Poller())
    assert result[0] == "ExitWorkspace"


def test_a_fresh_restart_of_this_clone_is_taken_once(tmp_path, monkeypatch):
    request = tmp_path / "restart"
    monkeypatch.setenv("LUCY_RESTART_FILE", str(request))
    request_restart()
    assert take_restart_request()
    assert not request.exists()
    assert not take_restart_request()


def test_a_stale_restart_is_dropped_and_another_clones_is_left(tmp_path, monkeypatch):
    request = tmp_path / "restart"
    monkeypatch.setenv("LUCY_RESTART_FILE", str(request))
    request_restart()
    old = request.stat().st_mtime - 60
    os.utime(request, (old, old))
    assert not take_restart_request()
    assert not request.exists()
    request.write_text(str(tmp_path / "other_clone"))
    assert not take_restart_request()
    assert request.exists()


def test_a_restart_request_leaves_the_loop_to_restart(state, tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_RESTART_FILE", str(tmp_path / "restart"))
    monkeypatch.setattr(tui, "take_restart_request", take_restart_request)
    monkeypatch.setattr(tui, "save_selection", lambda *_a: None)
    request_restart()
    result = tui._event_loop(Screen(keys=[-1]), _running_lucy(state), Poller())
    assert result[0] == "RestartWorkspace"


@pytest.mark.skipif(sys.platform == "win32", reason="the launcher screen does not run on Windows")
def test_a_restart_stops_the_packages_keeps_the_session_and_starts_the_launcher_again(monkeypatch):
    calls = []
    for name in ("load_workspace_env", "export_instance_env", "claim_launcher_pidfile", "release_launcher_pidfile"):
        monkeypatch.setattr(entry, name, lambda: None)
    monkeypatch.setattr(entry, "needs_tmux_session", lambda: True)
    monkeypatch.setattr(entry, "is_in_tmux", lambda: True)
    monkeypatch.setattr(entry, "guard_single_stack", lambda **_: True)
    monkeypatch.setattr(entry, "curses", SimpleNamespace(wrapper=lambda _main: ("RestartWorkspace", "state")))
    monkeypatch.setattr(entry, "stop_all_packages", lambda state: calls.append(("stop", state)))
    monkeypatch.setattr(entry, "run_shell_command", lambda cmd: calls.append(("shell", cmd)))
    monkeypatch.setattr(entry.os, "chdir", lambda path: calls.append(("cd", path)))
    monkeypatch.setattr(entry.shutil, "which", lambda _name: "/bin/pixi")
    monkeypatch.setattr(entry.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="minimal\n"))
    monkeypatch.setattr(entry.os, "execv", lambda path, argv: calls.append(("exec", argv)))
    monkeypatch.setattr(entry.sys, "argv", ["launcher"])
    monkeypatch.setenv("LUCY_NO_OPEN", "")
    monkeypatch.setenv("LUCY_FORCE_SINGLE_STACK", "")
    entry.run()
    assert calls == [
        ("cd", entry.LAUNCHER_ROOT),
        ("stop", "state"),
        ("cd", REPO_ROOT),
        ("exec", ["/bin/pixi", "run", "-e", "minimal", "--", "python", "-m", "launcher"]),
    ]
    assert os.environ["LUCY_NO_OPEN"] == "1" and os.environ["LUCY_FORCE_SINGLE_STACK"] == "1"


def test_a_launcher_crash_keeps_its_traceback_in_a_file(tmp_path, monkeypatch, capsys):
    import launcher.__main__ as entry

    monkeypatch.setattr(entry, "CRASH_LOG", tmp_path / "crash.log")
    monkeypatch.setattr(entry.sys.stdin, "isatty", lambda: False)
    entry.report_crash("Traceback: boom")
    assert (tmp_path / "crash.log").read_text() == "Traceback: boom"
    assert "crash.log" in capsys.readouterr().err


def test_a_crash_in_the_tui_is_reported_once_curses_has_ended(monkeypatch):
    def crash(_main):
        raise ValueError("boom")

    def endwin():
        raise RuntimeError("endwin() returned ERR")

    reports = []
    monkeypatch.setattr(entry, "curses", SimpleNamespace(wrapper=crash, endwin=endwin))
    monkeypatch.setattr(entry, "needs_tmux_session", lambda: False)
    monkeypatch.setattr(entry, "guard_single_stack", lambda out: True)
    monkeypatch.setattr(entry.os, "chdir", lambda _path: None)
    for name in ("load_workspace_env", "export_instance_env", "claim_launcher_pidfile", "release_launcher_pidfile"):
        monkeypatch.setattr(entry, name, lambda: None)
    monkeypatch.setattr(entry, "report_crash", reports.append)
    with pytest.raises(SystemExit):
        entry.run()
    assert "boom" in reports[0]
