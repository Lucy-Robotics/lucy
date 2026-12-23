# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_config_generator.robot_urdf import xacro_arguments
from lucy_config_generator.stack_inputs import StackInputs


def _inputs() -> StackInputs:
    return StackInputs(
        Path("/gen/controllers.yaml"),
        "/gen/ros2_control.xacro",
        ("limits:=/gen/l.yaml",),
    )


def test_emulator_backend_selects_mock_hardware_without_gazebo(tmp_path):
    args = xacro_arguments(tmp_path, "emulator", _inputs())
    assert "use_mock_hardware:=true" in args
    assert "use_gazebo_sim:=false" in args


def test_gazebo_backend_selects_gazebo_without_mock_hardware(tmp_path):
    args = xacro_arguments(tmp_path, "gazebo", _inputs())
    assert "use_gazebo_sim:=true" in args
    assert "use_mock_hardware:=false" in args


def test_arguments_carry_the_generated_controller_and_xacro_inputs(tmp_path):
    args = xacro_arguments(tmp_path, "emulator", _inputs())
    assert args[0] == str(tmp_path / "description/urdf/robot.urdf.xacro")
    assert "controller_config:=/gen/controllers.yaml" in args
    assert "ros2_control_file:=/gen/ros2_control.xacro" in args
    assert args[-2:] == [
        "limits:=/gen/l.yaml",
        "ros2_control_file:=/gen/ros2_control.xacro",
    ]
