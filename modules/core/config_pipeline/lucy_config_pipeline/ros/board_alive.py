from __future__ import annotations

from collections.abc import Callable
import math
import time

from control_msgs.msg import DynamicJointState
from rclpy.node import Node
from rclpy.wait_for_message import wait_for_message

DYNAMIC_JOINT_STATES_TOPIC = "/dynamic_joint_states"


def reports_voltage(message: DynamicJointState, joint: str) -> bool:
    if joint not in message.joint_names:
        return False
    values = message.interface_values[message.joint_names.index(joint)]
    if "voltage" not in values.interface_names:
        return False
    voltage = values.values[values.interface_names.index("voltage")]
    return math.isfinite(voltage) and voltage > 0.0


def make_wait_board_alive(node: Node) -> Callable[[str, float], bool]:
    def wait_board_alive(joint: str, timeout_sec: float) -> bool:
        deadline = time.monotonic() + timeout_sec
        while (remaining := deadline - time.monotonic()) > 0:
            ok, message = wait_for_message(
                DynamicJointState,
                node,
                DYNAMIC_JOINT_STATES_TOPIC,
                time_to_wait=remaining,
            )
            if ok and reports_voltage(message, joint):
                return True
        return False

    return wait_board_alive
