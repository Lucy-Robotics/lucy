# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from launch import LaunchDescription
from launch_ros.actions import Node

CONFIG = Path(__file__).resolve().parents[1] / "config"


def _node(package: str, executable: str, config: str) -> Node:
    return Node(
        package=package,
        executable=executable,
        output="screen",
        parameters=[str(CONFIG / config)],
    )


def generate_launch_description():
    return LaunchDescription(
        [
            _node("joy_teleop", "joy_teleop", "joy_teleop.yaml"),
            _node("ackermann_mux", "ackermann_mux", "mux.yaml"),
            _node("vesc_ackermann", "ackermann_to_vesc_node", "vesc.yaml"),
            _node("vesc_driver", "vesc_driver_node", "vesc.yaml"),
            _node("vesc_ackermann", "vesc_to_odom_node", "vesc.yaml"),
            _node("robocar_urdf", "robocar_joint_states.py", "vesc.yaml"),
        ]
    )
