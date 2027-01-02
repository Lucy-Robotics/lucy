# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import subprocess

from lucy_config_generator import spawn_controllers

CONTROLLERS_YAML = """
controller_manager:
  ros__parameters:
    update_rate: 100
    arm_controller: {type: joint_trajectory_controller/JointTrajectoryController}
    joint_state_broadcaster: {type: joint_state_broadcaster/JointStateBroadcaster}
    arm_torque_controller: {type: forward_command_controller/ForwardCommandController}
arm_torque_controller:
  ros__parameters:
    joints: [a]
    interface_name: torque_enable
"""


def _recorder(monkeypatch, returncode: int = 0) -> list[list[str]]:
    calls: list[list[str]] = []

    def run(command, check):
        calls.append(command)
        return subprocess.CompletedProcess(command, returncode)

    monkeypatch.setattr(spawn_controllers.subprocess, "run", run)
    return calls


def _yaml(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "controllers.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_spawns_every_declared_controller_in_one_spawner(monkeypatch, tmp_path):
    calls = _recorder(monkeypatch)
    assert spawn_controllers.main([str(_yaml(tmp_path, CONTROLLERS_YAML))]) == 0
    assert len(calls) == 1
    assert calls[0][:4] == ["ros2", "run", "controller_manager", "spawner"]
    assert calls[0][4:7] == [
        "joint_state_broadcaster",
        "arm_controller",
        "arm_torque_controller",
    ]


def test_bounds_the_wait_for_the_controller_manager(monkeypatch, tmp_path):
    calls = _recorder(monkeypatch)
    spawn_controllers.main([str(_yaml(tmp_path, CONTROLLERS_YAML))])
    command = calls[0]
    assert command[command.index("--controller-manager-timeout") + 1] == "60"
    assert command[command.index("--switch-timeout") + 1] == "10"


def test_returns_the_spawner_exit_code(monkeypatch, tmp_path):
    _recorder(monkeypatch, returncode=3)
    assert spawn_controllers.main([str(_yaml(tmp_path, CONTROLLERS_YAML))]) == 3


def test_fails_without_running_the_spawner_when_nothing_is_declared(
    monkeypatch, tmp_path
):
    calls = _recorder(monkeypatch)
    assert spawn_controllers.main([str(_yaml(tmp_path, "other: {}\n"))]) == 1
    assert calls == []


def test_a_robot_without_actuators_has_nothing_to_spawn(monkeypatch, tmp_path):
    calls = _recorder(monkeypatch)
    text = "controller_manager:\n  ros__parameters:\n    update_rate: 100\n"
    assert spawn_controllers.main([str(_yaml(tmp_path, text))]) == 0
    assert calls == []


def test_torque_controllers_can_be_left_out(monkeypatch, tmp_path):
    calls = _recorder(monkeypatch)
    path = _yaml(tmp_path, CONTROLLERS_YAML)
    assert spawn_controllers.main([str(path), "--skip-torque-enable"]) == 0
    assert "arm_controller" in calls[0]
    assert "arm_torque_controller" not in calls[0]
