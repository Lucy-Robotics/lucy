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

from launch_ros.actions import Node


def sim_camera_topics(active: dict) -> list[tuple[str, str]]:
    """LCP-facing (compressed) topics for every camera simulated in Gazebo."""
    cameras = active.get("cameras")
    if not isinstance(cameras, list):
        return []
    topics: list[tuple[str, str]] = []
    for cam in cameras:
        if not isinstance(cam, dict):
            continue
        topic = cam.get("topic")
        if not isinstance(topic, str) or not topic.strip():
            continue
        compressed_topic = cam.get("compressed_topic")
        if not isinstance(compressed_topic, str) or not compressed_topic.strip():
            continue
        if cam.get("external"):
            gz_topic = cam.get("sim_gz_topic")
            if not isinstance(gz_topic, str) or not gz_topic.strip():
                continue
        elif not cam.get("link"):
            continue
        topics.append((topic.strip(), compressed_topic.strip()))
    return topics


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
