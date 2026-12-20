# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Read the robot description the stack publishes."""

from __future__ import annotations

import rclpy
from rclpy.qos import DurabilityPolicy
from rclpy.qos import QoSProfile
from rclpy.signals import SignalHandlerOptions
from rclpy.wait_for_message import wait_for_message
from std_msgs.msg import String

TOPIC = "/robot_description"
TIMEOUT_S = 60


def read_robot_description() -> str:
    """Return the URDF robot_state_publisher has latched on ``/robot_description``."""
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node("lucy_mujoco")
    latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
    try:
        received, message = wait_for_message(
            String, node, TOPIC, qos_profile=latched, time_to_wait=TIMEOUT_S
        )
    finally:
        node.destroy_node()
        rclpy.shutdown()
    if not received:
        raise TimeoutError(f"no robot description on {TOPIC} within {TIMEOUT_S} s")
    return message.data
