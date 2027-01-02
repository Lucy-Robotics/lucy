# Copyright 2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Callable
import time

from geometry_msgs.msg import Point
from geometry_msgs.msg import Quaternion
from lucy_mujoco.simulation import Simulation
from nav_msgs.msg import Odometry
import rclpy
from rclpy.signals import SignalHandlerOptions

PERIOD_S = 1 / 30
STEADY_DECIMALS = 4


def base_pose(simulation: Simulation) -> Odometry:
    base = simulation.model.body(1).name
    place = simulation.data.body(base)
    x, y, z = place.xpos.round(STEADY_DECIMALS).tolist()
    qw, qx, qy, qz = place.xquat.round(STEADY_DECIMALS).tolist()
    message = Odometry(child_frame_id=base)
    message.header.frame_id = "odom"
    message.pose.pose.position = Point(x=x, y=y, z=z)
    message.pose.pose.orientation = Quaternion(x=qx, y=qy, z=qz, w=qw)
    return message


def base_pose_publisher(simulation: Simulation) -> Callable[[], None]:
    if simulation.model.body(1).dofnum[0] != 6:
        return lambda: None
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node("lucy_mujoco")
    publisher = node.create_publisher(Odometry, "/odom", 1)
    next_time = 0.0

    def publish() -> None:
        nonlocal next_time
        now = time.monotonic()
        if now >= next_time:
            next_time = now + PERIOD_S
            message = base_pose(simulation)
            message.header.stamp = node.get_clock().now().to_msg()
            publisher.publish(message)

    return publish
