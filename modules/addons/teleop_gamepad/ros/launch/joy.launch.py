# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import sys

from launch import LaunchDescription
from launch_ros.actions import Node

PARAMS = Path(__file__).resolve().parents[1] / "config" / "joy.yaml"


def generate_launch_description():
    mac = sys.platform == "darwin"
    return LaunchDescription(
        [
            Node(
                package="joy",
                executable="game_controller_node" if mac else "joy_node",
                output="screen",
                parameters=[str(PARAMS)],
                remappings=(
                    [("joy", "/lucy/teleop_gamepad/game_controller")] if mac else []
                ),
            )
        ]
    )
