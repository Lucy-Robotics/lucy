# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import Command
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from lucy_config_generator.robot_paths import robot_description_paths


def _rviz_config(package: str, name: str) -> str:
    return str(Path(get_package_share_directory(package)) / "config" / name)


def _rviz(config, use_sim_time=False) -> Node:
    return Node(
        package="rviz2",
        executable="rviz2",
        name="rviz2",
        output="screen",
        arguments=["--display-config", config],
        parameters=[{"use_sim_time": use_sim_time}],
    )


def rviz_launch_description(package: str, rviz_config: str) -> LaunchDescription:
    """Start RViz on a control stack that already runs."""
    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "use_sim_time",
                default_value="false",
                description="Use simulation time or real time",
            ),
            _rviz(
                _rviz_config(package, rviz_config), LaunchConfiguration("use_sim_time")
            ),
        ]
    )


def rviz_standalone_launch_description(
    package: str, rviz_config: str
) -> LaunchDescription:
    """Start RViz alone, on a stack that publishes the description and joint states."""
    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "rviz_config",
                default_value=_rviz_config(package, rviz_config),
                description=(
                    f"Display config .rviz path (default: {rviz_config} in this package)"
                ),
            ),
            _rviz(LaunchConfiguration("rviz_config")),
        ]
    )


def joint_preview_launch_description(
    package: str, rviz_config: str
) -> LaunchDescription:
    """Start sliders and RViz on the bare description, to check the URDF joint limits."""
    urdf, base = robot_description_paths(Path(get_package_share_directory(package)))
    # value_type=str: launch would otherwise parse the URDF as YAML.
    robot_description = ParameterValue(
        Command(
            [
                "xacro ",
                LaunchConfiguration("urdf_path"),
                " base_path:=",
                LaunchConfiguration("base_path"),
            ]
        ),
        value_type=str,
    )
    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "urdf_path",
                default_value=str(urdf),
                description="Top-level robot xacro",
            ),
            DeclareLaunchArgument(
                "base_path",
                default_value=str(base),
                description="Description root (meshes)",
            ),
            DeclareLaunchArgument(
                "rviz_config",
                default_value=_rviz_config(package, rviz_config),
                description="RViz display config",
            ),
            DeclareLaunchArgument(
                "jsp_gui",
                default_value="true",
                description="Spawn joint_state_publisher_gui (set false when an external "
                "publisher drives /joint_states)",
            ),
            Node(
                package="robot_state_publisher",
                executable="robot_state_publisher",
                name="robot_state_publisher",
                output="screen",
                parameters=[{"robot_description": robot_description}],
            ),
            Node(
                package="joint_state_publisher_gui",
                executable="joint_state_publisher_gui",
                name="joint_state_publisher_gui",
                output="screen",
                condition=IfCondition(LaunchConfiguration("jsp_gui")),
            ),
            _rviz(LaunchConfiguration("rviz_config")),
        ]
    )
