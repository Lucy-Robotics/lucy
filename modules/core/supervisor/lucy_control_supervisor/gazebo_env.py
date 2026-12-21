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

import os

from ament_index_python.packages import get_package_prefix
from ament_index_python.packages import get_package_share_directory
from launch.actions import SetEnvironmentVariable
from launch.substitutions import LaunchConfiguration


def is_headless(context) -> bool:
    return LaunchConfiguration("headless").perform(context).lower().strip() in (
        "true",
        "1",
        "yes",
    )


def gz_plugin_path(package: str) -> str:
    """Env plugin path, then gz_ros2_control's lib dir, then the robot's mock_sensor."""
    try:
        ros_lib = os.path.join(get_package_prefix("gz_ros2_control"), "lib")
    except Exception:
        try:
            share = get_package_share_directory("gz_ros2_control")
            ros_lib = os.path.join(os.path.dirname(share), "lib")
        except Exception:
            ros_lib = ""
    mock_sensor = os.path.join(get_package_prefix(package), "lib", "mock_sensor")
    paths = [os.environ.get("GZ_SIM_SYSTEM_PLUGIN_PATH", ""), ros_lib]
    if os.path.isdir(mock_sensor):
        paths.append(mock_sensor)
    return os.pathsep.join(p for p in paths if p)


def gpu_env_actions(context, *args, **kwargs):
    """Headless/Jetson EGL needs a writable runtime dir; GUI must keep the user session dir."""
    gpu_mode = os.environ.get("LUCY_GPU_MODE", "").lower()
    actions = []
    if is_headless(context) or gpu_mode in ("jetson", "nvidia"):
        actions.append(
            SetEnvironmentVariable(name="XDG_RUNTIME_DIR", value="/tmp/runtime-root")
        )
    if gpu_mode in ("jetson", "nvidia"):
        actions.extend(
            [
                SetEnvironmentVariable(
                    name="__EGL_VENDOR_LIBRARY_FILENAMES",
                    value="/usr/share/glvnd/egl_vendor.d/10_nvidia.json",
                ),
                SetEnvironmentVariable(
                    name="__GLX_VENDOR_LIBRARY_NAME", value="nvidia"
                ),
            ]
        )
    else:
        # NixOS: Pixi OGRE needs host Mesa EGL (GLX fails on Wayland/XWayland).
        nix_mesa = "/run/opengl-driver/share/glvnd/egl_vendor.d/50_mesa.json"
        if os.path.isfile(nix_mesa):
            actions.append(
                SetEnvironmentVariable(
                    name="__EGL_VENDOR_LIBRARY_FILENAMES", value=nix_mesa
                )
            )
    if not os.environ.get("GZ_IP"):
        actions.append(SetEnvironmentVariable(name="GZ_IP", value="127.0.0.1"))
    return actions
