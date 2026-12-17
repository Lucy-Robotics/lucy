# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import fields
from dataclasses import replace
import json

from ackermann_msgs.msg import AckermannDriveStamped
from lucy_teleop_gamepad.control_handover import should_disable
from lucy_teleop_gamepad.gamepad_mapping import command_from_axes
from lucy_teleop_gamepad.gamepad_mapping import deadman_held
from lucy_teleop_gamepad.gamepad_mapping import DriveCommand
from lucy_teleop_gamepad.gamepad_mapping import DriveLimits
from lucy_teleop_gamepad.gamepad_mapping import speed_scale_valid
from lucy_teleop_gamepad.gamepad_mapping import STOP
from rcl_interfaces.msg import SetParametersResult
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
ACTIVE_CLIENT_TOPIC = "/lucy/active_client"
RUNTIME_LOCKED = {field.name for field in fields(DriveLimits)} - {"speed_scale"}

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
        self._deadman = False
        self._active_client: str | None = None
        self._drive = self.create_publisher(AckermannDriveStamped, DRIVE_TOPIC, 1)
        self._status = self.create_publisher(String, STATUS_TOPIC, LATCHED)
        self.add_on_set_parameters_callback(self._on_set_parameters)
        self.create_subscription(Joy, JOY_TOPIC, self._on_joy, 1)
        self.create_subscription(
            String, ACTIVE_CLIENT_TOPIC, self._on_active_client, LATCHED
        )
        self.create_service(SetBool, ENABLE_SERVICE, self._on_enable)
        self._publish_status()

    def _publish_status(self) -> None:
        status = {
            "enabled": self._enabled,
            "max_speed": self._limits.max_speed,
            "speed_scale": self._limits.speed_scale,
            "deadman": self._deadman,
        }
        self._status.publish(String(data=json.dumps(status)))

    def _on_set_parameters(self, parameters) -> SetParametersResult:
        for parameter in parameters:
            if parameter.name in RUNTIME_LOCKED:
                return SetParametersResult(
                    successful=False, reason=f"{parameter.name} is set at startup only"
                )
            if parameter.name == "speed_scale" and not speed_scale_valid(
                float(parameter.value)
            ):
                return SetParametersResult(
                    successful=False, reason="speed_scale must be between 0 and 1"
                )
        scale = next((p.value for p in parameters if p.name == "speed_scale"), None)
        if scale is not None:
            self._limits = replace(self._limits, speed_scale=float(scale))
            self._publish_status()
        return SetParametersResult(successful=True)

    def _disable(self) -> None:
        self._enabled = False
        self._driving = False
        self._send(STOP)
        self._publish_status()

    def _on_active_client(self, message: String) -> None:
        previous, self._active_client = self._active_client, message.data
        if self._enabled and should_disable(previous, message.data):
            self._disable()

    def _send(self, command: DriveCommand) -> None:
        message = AckermannDriveStamped()
        message.header.stamp = self.get_clock().now().to_msg()
        message.header.frame_id = "base_link"
        message.drive.speed = command.speed
        message.drive.steering_angle = command.steering_angle
        self._drive.publish(message)

    def _on_joy(self, joy: Joy) -> None:
        deadman = deadman_held(joy.buttons, self._limits)
        if deadman != self._deadman:
            self._deadman = deadman
            self._publish_status()
        command = command_from_axes(joy.axes, self._limits)
        # Sticks at rest publish nothing, so navigation drives under the same RB lock.
        driving = self._enabled and deadman and command != STOP
        if driving:
            self._send(command)
        elif self._driving:
            self._send(STOP)
        self._driving = driving

    def _on_enable(self, request, response):
        if self._enabled and not request.data:
            self._disable()
        else:
            self._enabled = bool(request.data)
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
