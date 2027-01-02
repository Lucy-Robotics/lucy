# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""
JPEG topics of the simulated cameras.

ros_gz_bridge only emits raw images; the control panel reads compressed ones.
"""

import os
from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.actions import OpaqueFunction
from launch.substitutions import LaunchConfiguration
from lucy_gazebo.cameras import camera_compressor
import yaml


def _compressors(context):
    path = Path(LaunchConfiguration("cameras_file").perform(context))
    distro = os.environ.get("ROS_DISTRO", "jazzy").lower()
    cameras = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return [camera_compressor(distro, raw, compressed) for raw, compressed in cameras]


def generate_launch_description():
    return LaunchDescription(
        [
            DeclareLaunchArgument("cameras_file"),
            OpaqueFunction(function=_compressors),
        ]
    )
