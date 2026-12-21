#!/usr/bin/env python3
# Copyright 2026 Lucy Robotics Team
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

"""
Web control panel ROS API: lucy_api + lucy_config_pipeline, composed by ``lucy.launch.py``.

lucy_api starts only once ``/config/get`` is advertised (or after ``CONFIG_GET_WAIT_S``),
so the panel never connects before the config services exist.
"""

from pathlib import Path
import sys

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.actions import ExecuteProcess
from launch.actions import IncludeLaunchDescription
from launch.actions import OpaqueFunction
from launch.actions import RegisterEventHandler
from launch.actions import SetLaunchConfiguration
from launch.event_handlers import OnProcessExit
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch.substitutions import PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare

sys.path.insert(0, str(Path(__file__).resolve().parent))
from android.fast_cores import pinned_on_android  # noqa: E402, I100
from universal_api import start_lucy_api  # noqa: E402, I100

# Kept in step with lucy.launch.py's own BACKENDS.
BACKENDS = ("emulator", "gazebo", "mujoco", "hardware")
CONFIG_GET_SERVICE = "/config/get"
CONFIG_GET_WAIT_S = "120"


def _start_lucy_api_unless_shutting_down(context):
    if context.is_shutdown:
        return []
    return [pinned_on_android(action) for action in start_lucy_api(context)]


def _derive_real(context):
    """Set ``real`` (plain bool, for lucy_config_pipeline) from ``backend``."""
    backend = LaunchConfiguration("backend").perform(context)
    return [
        SetLaunchConfiguration("real", "true" if backend == "hardware" else "false")
    ]


def generate_launch_description():
    robot_package_arg = DeclareLaunchArgument(
        "robot_package",
        default_value="so_arm101_urdf",
        description=(
            "Robot package share used for hardware YAML paths "
            "in lucy_config_pipeline"
        ),
    )
    config_dir_arg = DeclareLaunchArgument(
        "config_dir",
        default_value="",
        description=(
            "Hardware config directory for lucy_config_pipeline. Empty -> "
            "$LUCY_CONFIG_DIR, else <data dir>/robots/<robot_package>/hardware "
            "(see lucy_config_generator.data_dir)"
        ),
    )

    backend_arg = DeclareLaunchArgument(
        "backend",
        # No default: neither the physical arm nor the simulated one is picked silently.
        choices=list(BACKENDS),
        description=(
            "emulator/gazebo/mujoco drive the calibration wizard's simulated arm; "
            "hardware drives the physical one"
        ),
    )

    config_pipeline_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            [
                PathJoinSubstitution(
                    [
                        FindPackageShare("lucy_config_pipeline"),
                        "launch",
                        "config_pipeline.launch.py",
                    ]
                )
            ]
        ),
        launch_arguments=[
            ("robot_package", LaunchConfiguration("robot_package")),
            ("config_dir", LaunchConfiguration("config_dir")),
            ("real", LaunchConfiguration("real")),
        ],
    )

    config_get_waiter = ExecuteProcess(
        cmd=[
            sys.executable,
            PathJoinSubstitution(
                [FindPackageShare("lucy_bringup"), "launch", "wait_for_service.py"]
            ),
            CONFIG_GET_SERVICE,
            CONFIG_GET_WAIT_S,
        ],
        name="wait_for_config_get",
        output="screen",
    )
    start_lucy_api_after_waiter = RegisterEventHandler(
        OnProcessExit(
            target_action=config_get_waiter,
            on_exit=lambda _event, context: _start_lucy_api_unless_shutting_down(
                context
            ),
        )
    )

    return LaunchDescription(
        [
            robot_package_arg,
            config_dir_arg,
            backend_arg,
            OpaqueFunction(function=_derive_real),
            start_lucy_api_after_waiter,
            config_get_waiter,
            config_pipeline_launch,
        ]
    )
