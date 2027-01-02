# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import fields
import json

from ackermann_msgs.msg import AckermannDriveStamped
from geometry_msgs.msg import Twist
from lucy_navigation.ackermann_command import AckermannLimits
from lucy_navigation.ackermann_command import command_from_twist
from lucy_navigation.drive_gate import DriveGate
from lucy_teleop_gamepad.gamepad_mapping import DriveCommand
from lucy_teleop_gamepad.gamepad_mapping import STOP
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSDurabilityPolicy
from rclpy.qos import QoSProfile
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import String
from std_srvs.srv import SetBool

ENABLE_SERVICE = "/lucy/navigation/enable"
STATUS_TOPIC = "/lucy/navigation/status"
CMD_VEL_TOPIC = "/cmd_vel"
NAV_DRIVE_TOPIC = "/nav_drive"
ACTIVE_CLIENT_TOPIC = "/lucy/active_client"
CMD_VEL_TIMEOUT = 0.5
TIMEOUT_CHECK_PERIOD = 0.1

LATCHED = QoSProfile(depth=1, durability=QoSDurabilityPolicy.TRANSIENT_LOCAL)


class CmdVelBridge(Node):
    def __init__(self) -> None:
        super().__init__("lucy_navigation_cmd_vel_bridge")
        self._limits = AckermannLimits(
            **{
                field.name: self.declare_parameter(field.name, field.default).value
                for field in fields(AckermannLimits)
            }
        )
        self._mode = self.declare_parameter("mode", "slam").value
        self._gate = DriveGate(CMD_VEL_TIMEOUT)
        self._drive = self.create_publisher(AckermannDriveStamped, NAV_DRIVE_TOPIC, 1)
        self._status = self.create_publisher(String, STATUS_TOPIC, LATCHED)
        self.create_subscription(Twist, CMD_VEL_TOPIC, self._on_cmd_vel, 1)
        self.create_subscription(
            String, ACTIVE_CLIENT_TOPIC, self._on_active_client, LATCHED
        )
        self.create_service(SetBool, ENABLE_SERVICE, self._on_enable)
        self.create_timer(TIMEOUT_CHECK_PERIOD, self._on_timeout_check)
        self._publish_status()

    def _now(self) -> float:
        return self.get_clock().now().nanoseconds * 1e-9

    def _publish_status(self) -> None:
        status = {"enabled": self._gate.enabled, "mode": self._mode}
        self._status.publish(String(data=json.dumps(status)))

    def _send(self, command: DriveCommand) -> None:
        message = AckermannDriveStamped()
        message.header.stamp = self.get_clock().now().to_msg()
        message.header.frame_id = "base_link"
        message.drive.speed = command.speed
        message.drive.steering_angle = command.steering_angle
        self._drive.publish(message)

    def _on_cmd_vel(self, twist: Twist) -> None:
        if self._gate.accept_command(self._now()):
            self._send(
                command_from_twist(twist.linear.x, twist.angular.z, self._limits)
            )

    def _on_timeout_check(self) -> None:
        if self._gate.timed_out(self._now()):
            self._send(STOP)

    def _on_active_client(self, message: String) -> None:
        if self._gate.on_active_client(message.data):
            self._send(STOP)
            self._publish_status()

    def _on_enable(self, request, response):
        if self._gate.set_enabled(bool(request.data)):
            self._send(STOP)
        self._publish_status()
        response.success = True
        response.message = "enabled" if self._gate.enabled else "disabled"
        return response


def main() -> None:
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = CmdVelBridge()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
