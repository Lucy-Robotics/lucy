#!/usr/bin/env python3
# Copyright 2025 Lucy Robotics Team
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

# Real robot / RViz-only: lucy_control_supervisor owns RSP + ros2_control_node
# + controller spawners (so pipeline RELOAD can re-activate them).

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from ament_index_python.packages import PackageNotFoundError
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    LogInfo,
    OpaqueFunction,
)
from launch.conditions import IfCondition
from launch_ros.actions import Node
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from lucy_config_generator.data_dir import resolve_config_dir
from lucy_config_generator.generated_files import generated_files
import yaml


_PKG_NAME = "robocar_urdf"


def _load_launch_defaults(package_root: Path) -> dict[str, str]:
    config_path = package_root / "config" / "control.launch.yaml"
    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise RuntimeError(f"Invalid launch defaults file: {config_path}")
    required = ("urdf_path", "base_path")
    missing = [key for key in required if key not in data or not str(data[key]).strip()]
    if missing:
        raise RuntimeError(f"Missing keys in {config_path}: {missing}")
    return {key: str(data[key]).strip() for key in required}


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
    defaults = _load_launch_defaults(package_root)
    # active.yaml in ~/.local/share/lucy is the source; ~/.cache/lucy follows it.
    config_dir = resolve_config_dir(_PKG_NAME)
    # Only the paths: the supervisor regenerates the cache before each start.
    generated = generated_files(config_dir)
    default_controllers_yaml = str(generated.controllers_yaml)
    default_urdf = str((package_root / defaults["urdf_path"]).resolve())
    default_base = str((package_root / defaults["base_path"]).resolve())

    try:
        supervisor_share = get_package_share_directory("lucy_control_supervisor")
    except Exception as e:
        raise RuntimeError(
            "lucy_control_supervisor package required for control.launch.py"
        ) from e

    controllers_yaml_arg = DeclareLaunchArgument(
        "controllers_yaml",
        default_value=default_controllers_yaml,
        description="controller_manager YAML (default: generated in ~/.cache/lucy)",
    )
    urdf_path_arg = DeclareLaunchArgument(
        "urdf_path",
        default_value=default_urdf,
        description="Top-level robot xacro path",
    )
    base_path_arg = DeclareLaunchArgument(
        "base_path",
        default_value=default_base,
        description="Base path for xacro mesh_dir",
    )
    use_mock_hardware_arg = DeclareLaunchArgument(
        "use_mock_hardware",
        default_value="false",
        description=(
            "Forwarded to xacro: LucySystemHardware with publish_actuators:=false "
            "(URDF clamping still applied, no micro-ROS publish)"
        ),
    )
    ros2_control_file_arg = DeclareLaunchArgument(
        "ros2_control_file",
        default_value=generated.ros2_control_file,
        description="ros2_control xacro basename, in the generated directory",
    )

    supervisor_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            [supervisor_share, "/launch/control_supervisor.launch.py"]
        ),
        launch_arguments={
            "urdf_path": LaunchConfiguration("urdf_path"),
            "base_path": LaunchConfiguration("base_path"),
            "controllers_yaml": LaunchConfiguration("controllers_yaml"),
            "use_gazebo_sim": "false",
            "use_mock_hardware": LaunchConfiguration("use_mock_hardware"),
            "gazebo_only": "false",
            "autostart": "true",
            "ros2_control_file": LaunchConfiguration("ros2_control_file"),
            "config_dir": str(config_dir),
            "package_root": str(package_root),
        }.items(),
    )

    return LaunchDescription(
        [
            controllers_yaml_arg,
            urdf_path_arg,
            base_path_arg,
            use_mock_hardware_arg,
            ros2_control_file_arg,
            supervisor_launch,
            Node(
                package="joy",
                executable="joy_node",
                output="screen",
                parameters=[str(package_root / "config" / "joy.yaml")],
            ),
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    str(package_root / "launch" / "webcam.launch.py")
                ),
            ),
            OpaqueFunction(function=_oak_camera, args=[package_root]),
            Node(
                package=_PKG_NAME,
                executable="robocar_emulator.py",
                output="screen",
                parameters=[str(package_root / "config" / "emulator.yaml")],
                condition=IfCondition(LaunchConfiguration("use_mock_hardware")),
            ),
        ]
    )
