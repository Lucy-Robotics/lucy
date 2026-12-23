# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from launch import LaunchDescription
from launch_ros.actions import Node

PARAMS = Path(__file__).resolve().parents[1] / "config" / "joy.yaml"


def generate_launch_description():
    return LaunchDescription(
        [
            Node(
                package="joy",
                executable="joy_node",
                output="screen",
                parameters=[str(PARAMS)],
            )
        ]
    )
