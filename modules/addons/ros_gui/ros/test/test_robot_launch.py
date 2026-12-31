# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from launch import LaunchContext
from launch.actions import DeclareLaunchArgument
from launch.utilities import normalize_to_list_of_substitutions
from launch.utilities import perform_substitutions
from launch_ros.actions import Node
from lucy_rviz import robot_launch
import pytest


@pytest.fixture
def robot(tmp_path, monkeypatch):
    monkeypatch.setattr(
        robot_launch, "get_package_share_directory", lambda _p: str(tmp_path)
    )
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "control.launch.yaml").write_text(
        "urdf_path: description/arm.xacro\nbase_path: description\n"
    )
    return tmp_path.resolve()


def _text(context, value):
    return perform_substitutions(context, normalize_to_list_of_substitutions(value))


def _defaults(description):
    return {
        entity.name: _text(LaunchContext(), entity.default_value)
        for entity in description.entities
        if isinstance(entity, DeclareLaunchArgument)
    }


def _started(description, **overrides):
    context = LaunchContext()
    context.launch_configurations.update({**_defaults(description), **overrides})
    return [
        entity.node_executable
        for entity in description.entities
        if isinstance(entity, Node)
        and (entity.condition is None or entity.condition.evaluate(context))
    ]


def test_rviz_on_a_running_stack_starts_nothing_else(robot):
    description = robot_launch.rviz_launch_description("arm_urdf", "arm.rviz")
    assert _started(description) == ["rviz2"]


def test_standalone_rviz_opens_the_display_config_of_the_robot(robot):
    description = robot_launch.rviz_standalone_launch_description(
        "arm_urdf", "arm.rviz"
    )
    config = _defaults(description)["rviz_config"]
    assert Path(config).resolve() == robot / "config" / "arm.rviz"


def test_joint_preview_shows_the_description_the_robot_names(robot):
    description = robot_launch.joint_preview_launch_description("arm_urdf", "arm.rviz")
    defaults = _defaults(description)
    assert defaults["urdf_path"] == str(robot / "description" / "arm.xacro")
    assert defaults["base_path"] == str(robot / "description")


def test_joint_preview_leaves_the_sliders_out_for_another_publisher(robot):
    description = robot_launch.joint_preview_launch_description("arm_urdf", "arm.rviz")
    sliders = "joint_state_publisher_gui"
    assert sliders in _started(description)
    assert sliders not in _started(description, jsp_gui="false")
