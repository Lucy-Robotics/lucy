import os
from types import SimpleNamespace

from launcher.robot_switch import take_backend_request, take_robot_request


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
