# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from launch import LaunchContext
from launch.actions import DeclareLaunchArgument
from launch.actions import IncludeLaunchDescription
from launch.actions import LogInfo
from launch.utilities import normalize_to_list_of_substitutions
from launch.utilities import perform_substitutions
from lucy_control_supervisor import robot_launch
import pytest


@pytest.fixture
def robot(tmp_path, monkeypatch):
    monkeypatch.setattr(robot_launch, "resolve_config_dir", lambda _p: tmp_path / "hw")
    monkeypatch.setattr(
        robot_launch, "get_package_share_directory", lambda _p: str(tmp_path / "share")
    )
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "control.launch.yaml").write_text(
        "urdf_path: description/robot.xacro\nbase_path: description\n"
    )
    return tmp_path


def _supervisor_arguments(description, **overrides):
    context = LaunchContext()

    def text(value):
        return perform_substitutions(context, normalize_to_list_of_substitutions(value))

    for entity in description.entities:
        if isinstance(entity, DeclareLaunchArgument):
            context.launch_configurations[entity.name] = overrides.get(
                entity.name, text(entity.default_value)
            )
    include = next(
        e for e in description.entities if isinstance(e, IncludeLaunchDescription)
    )
    return {text(name): text(value) for name, value in include.launch_arguments}


def test_the_stack_drives_the_real_robot_unless_mock_hardware_is_asked(robot):
    description = robot_launch.control_launch_description("robot_urdf", robot)
    assert _supervisor_arguments(description)["use_mock_hardware"] == "false"
    mock = _supervisor_arguments(description, use_mock_hardware="true")
    assert mock["use_mock_hardware"] == "true"
    assert mock["urdf_path"] == str(robot / "description" / "robot.xacro")


def test_only_a_robot_that_asks_for_it_gets_a_bridge_before_calibration(robot):
    plain = robot_launch.control_launch_description("robot_urdf", robot)
    wizard = robot_launch.control_launch_description(
        "robot_urdf", robot, bridge_when_uncalibrated=True
    )
    assert _supervisor_arguments(plain)["bridge_when_uncalibrated"] == "false"
    assert _supervisor_arguments(wizard)["bridge_when_uncalibrated"] == "true"


def test_what_a_robot_adds_starts_after_the_stack(robot):
    extra = LogInfo(msg="camera")
    description = robot_launch.control_launch_description("robot_urdf", robot, extra)
    assert description.entities[-1] is extra


def test_a_missing_path_names_the_file_and_the_key(robot):
    (robot / "config" / "control.launch.yaml").write_text("urdf_path: a.xacro\n")
    with pytest.raises(RuntimeError, match="control.launch.yaml.*base_path"):
        robot_launch.control_launch_description("robot_urdf", robot)
