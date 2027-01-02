# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""JPEG republishers of the cameras simulated in Gazebo."""

from __future__ import annotations

from launch_ros.actions import Node


def camera_compressor(ros_distro: str, topic: str, compressed_topic: str) -> Node:
    safe = "".join(c if c.isalnum() else "_" for c in compressed_topic).strip("_")
    if ros_distro == "humble":
        return Node(
            package="image_transport",
            executable="republish",
            name="camera_compressor_" + safe,
            arguments=["raw", "compressed"],
            remappings=[
                ("in", topic),
                ("out/compressed", compressed_topic),
            ],
            parameters=[{"use_sim_time": True}],
            output="screen",
        )
    return Node(
        package="image_transport",
        executable="republish",
        name="camera_compressor_" + safe,
        remappings=[
            ("in", topic),
            ("out/compressed", compressed_topic),
        ],
        parameters=[
            {
                "use_sim_time": True,
                "in_transport": "raw",
                "out_transport": "compressed",
            }
        ],
        output="screen",
    )
