# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from types import SimpleNamespace

from lucy_control_supervisor import state_file
from lucy_control_supervisor.state_machine import Event
from lucy_control_supervisor.state_machine import State
from mixin_host import Host
from mixin_host import stack_config


def _ready_host(tmp_path):
    host = Host(tmp_path / "state", cfg=stack_config(tmp_path, use_mock_hardware=True))
    host._runner.job = SimpleNamespace(names=[], finished=True, result=lambda: [])
    host._machine.dispatch(Event.RESTART)
    for _ in range(20):
        if host.state is State.READY:
            break
        host.advance(host.DISCOVERY_SETTLE_S)
    assert host.state is State.READY
    return host


def test_marker_holds_cm_pid_and_active_count_once_ready(tmp_path):
    host = _ready_host(tmp_path)
    assert host.ready_file.read_text() == f"42 {host._run.n_active}\n"


def test_marker_is_cleared_on_stop_and_when_degraded(tmp_path):
    host = _ready_host(tmp_path)
    host._set_degraded([SimpleNamespace(name="arm", state="inactive")], 1)
    assert not host.ready_file.exists()
    host._degraded = False
    host._publish_state()
    assert host.ready_file.exists()
    host._machine.dispatch(Event.RESTART)
    assert host.state is State.STOPPING
    assert not host.ready_file.exists()


def test_no_marker_without_a_controller_manager_pid(tmp_path):
    host = _ready_host(tmp_path)
    host._runner.cm_pid = lambda: None
    host._publish_state()
    assert not host.ready_file.exists()


def test_unwritable_marker_does_not_stop_the_state_file(tmp_path):
    host = _ready_host(tmp_path)
    host.ready_file = tmp_path / "missing" / "ready"
    host._publish_state()
    assert host.state_file.exists()


def test_ready_file_follows_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("LUCY_CONTROL_READY_FILE", str(tmp_path / "r"))
    assert state_file.control_ready_file() == tmp_path / "r"
    monkeypatch.delenv("LUCY_CONTROL_READY_FILE")
    monkeypatch.setattr(state_file.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(state_file.os, "getuid", lambda: 7, raising=False)
    assert state_file.control_ready_file() == tmp_path / "lucy_control_ready.7"
