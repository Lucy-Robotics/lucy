# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import fields
from dataclasses import replace
import json

from ackermann_msgs.msg import AckermannDriveStamped
from lucy_teleop_gamepad.control_handover import should_disable
from lucy_teleop_gamepad.controls import load_settings
from lucy_teleop_gamepad.controls import parse_controls
from lucy_teleop_gamepad.controls import PROFILE_DEFAULTS
from lucy_teleop_gamepad.controls import save_settings
from lucy_teleop_gamepad.controls import settings_file
from lucy_teleop_gamepad.drive_session import DriveSession
from lucy_teleop_gamepad.gamepad_mapping import DriveCommand
from lucy_teleop_gamepad.gamepad_mapping import DriveLimits
from lucy_teleop_gamepad.gamepad_mapping import speed_scale_valid
from rcl_interfaces.msg import SetParametersResult
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSDurabilityPolicy
from rclpy.qos import QoSProfile
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import Joy
from std_msgs.msg import Bool
from std_msgs.msg import String
from std_srvs.srv import SetBool

ENABLE_SERVICE = "/lucy/teleop_gamepad/enable"
STATUS_TOPIC = "/lucy/teleop_gamepad/status"
JOY_TOPIC = "/joy"
DRIVE_TOPIC = "/drive"
ACTIVE_CLIENT_TOPIC = "/lucy/active_client"
# The mux lock: false unlocks every drive input for 0.1 s, so it follows the deadman binding.
DRIVE_ENABLE_TOPIC = "/drive_enable"
NAVIGATION_ENABLE_SERVICE = "/lucy/navigation/enable"
NAVIGATION_STATUS_TOPIC = "/lucy/navigation/status"
DEFAULT_CONTROLLER = "xbox"
RUNTIME_LOCKED = {field.name for field in fields(DriveLimits)} - {"speed_scale"}

LATCHED = QoSProfile(depth=1, durability=QoSDurabilityPolicy.TRANSIENT_LOCAL)


class GamepadTeleop(Node):
    def __init__(self) -> None:
        super().__init__("lucy_teleop_gamepad")
        limits = DriveLimits(
            **{
                field.name: self.declare_parameter(field.name, field.default).value
                for field in fields(DriveLimits)
            }
        )
        self._settings_file = settings_file()
        self._controller, controls = self._load_settings()
        self.declare_parameter("controller", self._controller)
        self.declare_parameter("controls", json.dumps(controls.to_dict()))
        self._session = DriveSession(controls, limits)
        self._navigation_enabled = False
        self._active_client: str | None = None
        self._drive = self.create_publisher(AckermannDriveStamped, DRIVE_TOPIC, 1)
        self._drive_enable = self.create_publisher(Bool, DRIVE_ENABLE_TOPIC, 1)
        self._status = self.create_publisher(String, STATUS_TOPIC, LATCHED)
        self._navigation = self.create_client(SetBool, NAVIGATION_ENABLE_SERVICE)
        self.add_on_set_parameters_callback(self._on_set_parameters)
        self.create_subscription(Joy, JOY_TOPIC, self._on_joy, 1)
        self.create_subscription(
            String, ACTIVE_CLIENT_TOPIC, self._on_active_client, LATCHED
        )
        self.create_subscription(
            String, NAVIGATION_STATUS_TOPIC, self._on_navigation_status, LATCHED
        )
        self.create_service(SetBool, ENABLE_SERVICE, self._on_enable)
        self._publish_status()

    def _load_settings(self):
        if self._settings_file.is_file():
            try:
                return load_settings(self._settings_file)
            except (OSError, ValueError, KeyError, TypeError) as error:
                self.get_logger().warning(f"{self._settings_file} ignored: {error}")
        return DEFAULT_CONTROLLER, PROFILE_DEFAULTS[DEFAULT_CONTROLLER]

    def _publish_status(self) -> None:
        session = self._session
        status = {
            "enabled": session.enabled,
            "max_speed": session.limits.max_speed,
            "speed_scale": session.limits.speed_scale,
            "deadman": session.deadman,
            "controller": self._controller,
            "controls": session.controls.to_dict(),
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
        values = {parameter.name: parameter.value for parameter in parameters}
        if "controller" in values or "controls" in values:
            controller = values.get("controller", self._controller)
            current = json.dumps(self._session.controls.to_dict())
            try:
                controls = parse_controls(values.get("controls", current), controller)
                save_settings(self._settings_file, controller, controls)
            except (ValueError, OSError) as error:
                return SetParametersResult(successful=False, reason=str(error))
            self._controller = controller
            self._send(self._session.set_controls(controls))
        if "speed_scale" in values:
            self._session.limits = replace(
                self._session.limits, speed_scale=float(values["speed_scale"])
            )
        self._publish_status()
        return SetParametersResult(successful=True)

    def _disable(self) -> None:
        self._send(self._session.disable())
        self._publish_status()

    def _on_active_client(self, message: String) -> None:
        previous, self._active_client = self._active_client, message.data
        if self._session.enabled and should_disable(previous, message.data):
            self._disable()

    def _on_navigation_status(self, message: String) -> None:
        try:
            self._navigation_enabled = bool(json.loads(message.data).get("enabled"))
        except (ValueError, AttributeError):
            self._navigation_enabled = False

    def _send(self, command: DriveCommand | None) -> None:
        if command is None:
            return
        message = AckermannDriveStamped()
        message.header.stamp = self.get_clock().now().to_msg()
        message.header.frame_id = "base_link"
        message.drive.speed = command.speed
        message.drive.steering_angle = command.steering_angle
        self._drive.publish(message)

    def _on_joy(self, joy: Joy) -> None:
        outcome = self._session.on_joy(joy.buttons, joy.axes, self._navigation_enabled)
        if outcome.unlock:
            self._drive_enable.publish(Bool(data=False))
        self._send(outcome.drive)
        if outcome.status_changed:
            self._publish_status()
        request = outcome.navigation_request
        if request is not None and self._navigation.service_is_ready():
            self._navigation.call_async(SetBool.Request(data=request))

    def _on_enable(self, request, response):
        if self._session.enabled and not request.data:
            self._disable()
        else:
            self._session.enabled = bool(request.data)
            self._publish_status()
        response.success = True
        response.message = "enabled" if self._session.enabled else "disabled"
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
