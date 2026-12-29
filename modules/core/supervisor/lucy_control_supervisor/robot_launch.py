# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""
The launch files every robot description package shares.

A robot's ``launch/<name>.launch.py`` returns the matching function below.
"""

from __future__ import annotations

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from lucy_config_generator.data_dir import resolve_config_dir
from lucy_config_generator.generated_files import generated_files
import yaml


def _description_paths(package_root: Path) -> tuple[str, str]:
    """Return the xacro and the mesh root that config/control.launch.yaml names."""
    config_path = package_root / "config" / "control.launch.yaml"
    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise RuntimeError(f"Invalid launch defaults file: {config_path}")
    keys = ("urdf_path", "base_path")
    missing = [key for key in keys if not str(data.get(key) or "").strip()]
    if missing:
        raise RuntimeError(f"Missing keys in {config_path}: {missing}")
    urdf, base = (str(package_root / str(data[key]).strip()) for key in keys)
    return urdf, base


def control_launch_description(
    package: str, package_root: Path, *extra, bridge_when_uncalibrated: bool = False
) -> LaunchDescription:
    """
    Start the control stack of a robot, whose processes lucy_control_supervisor owns.

    ``use_mock_hardware`` defaults to false, the real robot. ``extra`` starts with the stack.
    ``bridge_when_uncalibrated`` lets a calibration wizard read the servos of a new arm.
    """
    urdf, base = _description_paths(package_root)
    config_dir = resolve_config_dir(package)
    # Only the paths: the supervisor regenerates the cache before each start.
    generated = generated_files(config_dir)
    arguments = {
        "controllers_yaml": (
            str(generated.controllers_yaml),
            "controller_manager YAML (default: generated in ~/.cache/lucy)",
        ),
        "urdf_path": (urdf, "Top-level robot xacro path"),
        "base_path": (base, "Base path for xacro mesh_dir"),
        "use_mock_hardware": (
            "false",
            "Forwarded to xacro: EmulatorSystem from the emulator backend "
            "(position follows the command, clamped to the URDF limits)",
        ),
        "ros2_control_file": (
            generated.ros2_control_file,
            "ros2_control xacro basename, in the generated directory",
        ),
    }
    share = get_package_share_directory("lucy_control_supervisor")
    supervisor = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(f"{share}/launch/control_supervisor.launch.py"),
        launch_arguments={
            **{name: LaunchConfiguration(name) for name in arguments},
            "autostart": "true",
            "config_dir": str(config_dir),
            "package_root": str(package_root),
            "bridge_when_uncalibrated": str(bridge_when_uncalibrated).lower(),
        }.items(),
    )
    declared = [
        DeclareLaunchArgument(name, default_value=default, description=description)
        for name, (default, description) in arguments.items()
    ]
    return LaunchDescription([*declared, supervisor, *extra])
