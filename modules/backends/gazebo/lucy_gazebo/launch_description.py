# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""
Gazebo Harmonic sim + ros2_control (sim spawners) for a robot description package.

A robot package's ``launch/gazebo.launch.py`` returns ``gazebo_launch_description(...)``.

``headless:=true`` runs gz-sim server-only with EGL rendering
(``gz sim -s -r --headless-rendering``) so camera sensors keep producing
frames without an X server, and the ros_gz camera bridge stays functional.
"""

from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path
import sys

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.actions import ExecuteProcess
from launch.actions import IncludeLaunchDescription
from launch.actions import OpaqueFunction
from launch.actions import SetEnvironmentVariable
from launch.actions import TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from lucy_config_generator.controller_names import controllers_to_spawn
from lucy_config_generator.data_dir import resolve_config_dir
from lucy_config_generator.definition import generation_source
from lucy_config_generator.ensure import ensure_generated
from lucy_config_generator.generated_files import GeneratedFiles
from lucy_gazebo.cameras import camera_compressor
from lucy_gazebo.cameras import sim_camera_topics
from lucy_gazebo.environment import gpu_env_actions
from lucy_gazebo.environment import gz_plugin_path
from lucy_gazebo.environment import is_headless
import yaml


@lru_cache(maxsize=None)
def _hardware_dir(package: str) -> Path:
    return resolve_config_dir(package)


@lru_cache(maxsize=None)
def _generated(package: str, pkg_share: str) -> GeneratedFiles:
    """Bring ~/.cache/lucy up to date with active.yaml (gazebo.xacro, bridge, controllers)."""
    return ensure_generated(_hardware_dir(package), Path(pkg_share), package)


def _active_config(package: str, pkg_share: str) -> dict:
    try:
        data = yaml.safe_load(
            generation_source(_hardware_dir(package), Path(pkg_share), package)
        )
    except (OSError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def _create_spawner(name: str, delay: float = 0.0):
    spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=[name, "--switch-timeout", "10"],
        output="screen",
        parameters=[{"use_sim_time": True}],
    )
    if delay > 0.0:
        return TimerAction(period=delay, actions=[spawner])
    return spawner


def _spawner_actions_from_yaml(context, *args, **kwargs):
    yaml_path = LaunchConfiguration("controllers_yaml").perform(context)
    names = controllers_to_spawn(Path(yaml_path))
    return [
        _create_spawner(name, delay=float(idx * 2)) for idx, name in enumerate(names)
    ]


def gazebo_launch_description(
    package: str, urdf: str, ros2_control_xacro: str, entity: str
) -> LaunchDescription:
    """
    Gazebo launch of ``package``: ``description/urdf/<urdf>`` spawned as ``entity``.

    ``ros2_control_xacro`` is the default generated ros2_control xacro basename.
    """
    ros_distro = os.environ.get("ROS_DISTRO", "jazzy").lower()
    pkg_share = get_package_share_directory(package)
    default_base = os.path.join(pkg_share, "description")
    generated = _generated(package, pkg_share)

    base_path_arg = DeclareLaunchArgument(
        "base_path",
        default_value=default_base,
        description="Base path for xacro (mesh_dir)",
    )
    controllers_yaml_arg = DeclareLaunchArgument(
        "controllers_yaml",
        default_value=str(generated.controllers_yaml),
        description="Absolute path to controllers.yaml (default: generated in ~/.cache/lucy)",
    )
    urdf_path_arg = DeclareLaunchArgument(
        "urdf_path",
        default_value=os.path.join(default_base, "urdf", urdf),
        description="Top-level robot xacro",
    )
    ros2_control_file_arg = DeclareLaunchArgument(
        "ros2_control_file",
        default_value=ros2_control_xacro,
        description="ros2_control xacro basename, in the generated directory",
    )
    headless_arg = DeclareLaunchArgument(
        "headless",
        default_value="false",
        description=(
            "If true: run gz-sim server-only with EGL rendering "
            "(-s -r --headless-rendering). Camera sensors keep producing frames "
            "without an X server, so the ros_gz camera bridge stays functional."
        ),
    )

    bridge = Node(
        package="ros_gz_bridge",
        executable="parameter_bridge",
        parameters=[
            {
                "use_sim_time": True,
                "config_file": str(generated.ros2_control_dir / "gazebo_bridge.yaml"),
            }
        ],
        remappings=[("/world/default/clock", "/clock")],
        output="screen",
    )

    # ros_gz_bridge can only emit raw Image; the LCP wants JPEG CompressedImage.
    # For every simulated camera (robot-mounted + external world camera), republish
    # the bridged raw topic -> the compressed topic the LCP subscribes to.
    camera_compressors = [
        camera_compressor(ros_distro, topic, compressed_topic)
        for topic, compressed_topic in sim_camera_topics(
            _active_config(package, pkg_share)
        )
    ]

    try:
        gz_sim_launch_path = os.path.join(
            get_package_share_directory("ros_gz_sim"), "launch", "gz_sim.launch.py"
        )
    except Exception as e:
        raise RuntimeError(
            "ros_gz_sim package is required for gazebo.launch.py "
            "(install ros-jazzy-ros-gz-sim or source the workspace)"
        ) from e
    default_world = os.path.join(pkg_share, "worlds", "default.sdf")

    def gazebo_actions(context, *args, **kwargs):
        headless = is_headless(context)
        is_darwin = sys.platform == "darwin"
        # macOS cannot run the gz server and the Qt GUI in one process: Cocoa needs
        # the GUI on the main thread, so `gz sim` refuses and exits(-1) unless given
        # -s or -g (gazebosim/gz-sim#44, enforced in the ruby entry point). Run the
        # server with -s here and start `gz sim -g` as a second process below.
        if headless:
            gz_args = f"-s -r --headless-rendering {default_world}"
        elif is_darwin:
            gz_args = f"-s -r {default_world}"
        else:
            gz_args = f"-r {default_world}"
        actions = [
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(gz_sim_launch_path),
                launch_arguments={"gz_args": gz_args}.items(),
            )
        ]
        if is_darwin and not headless:
            # Delayed so the server's transport is advertising before the GUI connects.
            actions.append(
                TimerAction(
                    period=6.0,
                    actions=[
                        OpaqueFunction(function=gpu_env_actions),
                        ExecuteProcess(
                            cmd=["gz", "sim", "-g"], name="gazebo_gui", output="screen"
                        )
                    ],
                )
            )
        return actions

    spawn_robot = TimerAction(
        period=8.0,
        actions=[
            OpaqueFunction(function=gpu_env_actions),
            Node(
                package="ros_gz_sim",
                executable="create",
                arguments=["-name", entity, "-topic", "robot_description", "-z", "0.0"],
                output="screen",
                parameters=[{"use_sim_time": True}],
            )
        ],
    )

    supervisor = Node(
        package="lucy_control_supervisor",
        executable="control_supervisor_node",
        name="lucy_control_supervisor",
        output="screen",
        parameters=[
            {
                "urdf_path": LaunchConfiguration("urdf_path"),
                "base_path": LaunchConfiguration("base_path"),
                "controllers_yaml": LaunchConfiguration("controllers_yaml"),
                "use_gazebo_sim": True,
                "gazebo_only": True,
                "ros2_control_file": LaunchConfiguration("ros2_control_file"),
                "config_dir": str(_hardware_dir(package)),
                "package_root": pkg_share,
            }
        ],
    )

    return LaunchDescription(
        [
            base_path_arg,
            controllers_yaml_arg,
            urdf_path_arg,
            ros2_control_file_arg,
            headless_arg,
            OpaqueFunction(function=gpu_env_actions),
            SetEnvironmentVariable(name="GZ_SIM_RESOURCE_PATH", value=pkg_share),
            SetEnvironmentVariable(
                name="GZ_SIM_SYSTEM_PLUGIN_PATH", value=gz_plugin_path(package)
            ),
            supervisor,
            OpaqueFunction(function=_spawner_actions_from_yaml),
            OpaqueFunction(function=gazebo_actions),
            spawn_robot,
            bridge,
            *camera_compressors,
        ]
    )
