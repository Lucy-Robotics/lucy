# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import fields
import json

from ackermann_msgs.msg import AckermannDriveStamped
from lucy_teleop_gamepad.gamepad_mapping import command_from_axes
from lucy_teleop_gamepad.gamepad_mapping import deadman_held
from lucy_teleop_gamepad.gamepad_mapping import DriveCommand
from lucy_teleop_gamepad.gamepad_mapping import DriveLimits
from lucy_teleop_gamepad.gamepad_mapping import STOP
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSDurabilityPolicy
from rclpy.qos import QoSProfile
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import Joy
from std_msgs.msg import String
from std_srvs.srv import SetBool

ENABLE_SERVICE = "/lucy/teleop_gamepad/enable"
STATUS_TOPIC = "/lucy/teleop_gamepad/status"
JOY_TOPIC = "/joy"
DRIVE_TOPIC = "/drive"

LATCHED = QoSProfile(depth=1, durability=QoSDurabilityPolicy.TRANSIENT_LOCAL)


class GamepadTeleop(Node):
    def __init__(self) -> None:
        super().__init__("lucy_teleop_gamepad")
        self._limits = DriveLimits(
            **{
                field.name: self.declare_parameter(field.name, field.default).value
                for field in fields(DriveLimits)
            }
        )
        self._enabled = False
        self._driving = False
        self._drive = self.create_publisher(AckermannDriveStamped, DRIVE_TOPIC, 1)
        self._status = self.create_publisher(String, STATUS_TOPIC, LATCHED)
        self.create_subscription(Joy, JOY_TOPIC, self._on_joy, 1)
        self.create_service(SetBool, ENABLE_SERVICE, self._on_enable)
        self._publish_status()

    def _publish_status(self) -> None:
        self._status.publish(String(data=json.dumps({"enabled": self._enabled})))

    def _send(self, command: DriveCommand) -> None:
        message = AckermannDriveStamped()
        message.header.stamp = self.get_clock().now().to_msg()
        message.header.frame_id = "base_link"
        message.drive.speed = command.speed
        message.drive.steering_angle = command.steering_angle
        self._drive.publish(message)

    def _on_joy(self, joy: Joy) -> None:
        driving = self._enabled and deadman_held(joy.buttons, self._limits)
        if driving:
            self._send(command_from_axes(joy.axes, self._limits))
        elif self._driving:
            self._send(STOP)
        self._driving = driving

    def _on_enable(self, request, response):
        was_enabled = self._enabled
        self._enabled = bool(request.data)
        if was_enabled and not self._enabled:
            self._send(STOP)
            self._driving = False
        self._publish_status()
        response.success = True
        response.message = "enabled" if self._enabled else "disabled"
        return response


def main() -> None:
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = GamepadTeleop()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
