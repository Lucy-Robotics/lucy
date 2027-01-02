#!/usr/bin/env python3
# Copyright 2025-2027 Lucy Robotics Team
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

from pathlib import Path

from ament_index_python.packages import (
    get_package_share_directory,
    PackageNotFoundError,
)
from launch.actions import IncludeLaunchDescription, LogInfo, OpaqueFunction
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from lucy_control_supervisor.robot_launch import control_launch_description


def _oak_camera(context, package_root: Path):
    if LaunchConfiguration("use_mock_hardware").perform(context) == "true":
        return []
    try:
        get_package_share_directory("depthai_ros_driver")
        oak_share = get_package_share_directory("lucy_oak_camera")
    except PackageNotFoundError as missing:
        return [LogInfo(msg=f"robocar: the OAK camera stays off, {missing}")]
    return [
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(f"{oak_share}/launch/oak.launch.py"),
            launch_arguments={
                "params_file": str(package_root / "config" / "oak.yaml")
            }.items(),
        )
    ]


def generate_launch_description():
    package_root = Path(__file__).resolve().parents[1]
    return control_launch_description(
        "robocar_urdf",
        package_root,
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                str(package_root / "launch" / "webcam.launch.py")
            ),
        ),
        OpaqueFunction(function=_oak_camera, args=[package_root]),
        Node(
            package="robocar_urdf",
            executable="robocar_emulator.py",
            output="screen",
            parameters=[str(package_root / "config" / "emulator.yaml")],
            condition=IfCondition(LaunchConfiguration("use_mock_hardware")),
        ),
    )
