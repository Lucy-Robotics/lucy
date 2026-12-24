# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_config_generator.controller_names import controllers_to_spawn
from lucy_config_generator.controller_names import torque_enable_controllers

CONTROLLERS_YAML = """
controller_manager:
  ros__parameters:
    update_rate: 100
    so_arm_controller:
      type: joint_trajectory_controller/JointTrajectoryController
    joint_state_broadcaster:
      type: joint_state_broadcaster/JointStateBroadcaster
    so_arm_torque_enable_controller:
      type: forward_command_controller/ForwardCommandController
joint_state_broadcaster:
  ros__parameters: {}
so_arm_controller:
  ros__parameters:
    joints: [Rotation, Pitch]
so_arm_torque_enable_controller:
  ros__parameters:
    joints: [Rotation, Pitch, Elbow, Wrist_Pitch, Wrist_Roll, Jaw]
    interface_name: torque_enable
"""


def _write(tmp_path: Path) -> Path:
    path = tmp_path / "controllers.yaml"
    path.write_text(CONTROLLERS_YAML, encoding="utf-8")
    return path


def test_spawn_list_skips_torque_controllers_by_default(tmp_path: Path):
    assert controllers_to_spawn(_write(tmp_path)) == [
        "joint_state_broadcaster",
        "so_arm_controller",
    ]


def test_spawn_list_puts_the_joint_state_broadcaster_first(tmp_path: Path):
    assert controllers_to_spawn(_write(tmp_path), include_torque_enable=True) == [
        "joint_state_broadcaster",
        "so_arm_controller",
        "so_arm_torque_enable_controller",
    ]


def test_torque_controllers_are_listed_with_their_joints(tmp_path: Path):
    assert torque_enable_controllers(_write(tmp_path)) == [
        (
            "so_arm_torque_enable_controller",
            ["Rotation", "Pitch", "Elbow", "Wrist_Pitch", "Wrist_Roll", "Jaw"],
        )
    ]


def test_spawn_list_is_empty_without_a_controller_manager(tmp_path: Path):
    path = tmp_path / "controllers.yaml"
    path.write_text("other: {}\n", encoding="utf-8")
    assert controllers_to_spawn(path) == []
