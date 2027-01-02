# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import fields
from dataclasses import replace
import json
import os
import time

from ackermann_msgs.msg import AckermannDriveStamped
from lucy_teleop_gamepad.control_handover import should_disable
from lucy_teleop_gamepad.controls import held
from lucy_teleop_gamepad.drive_session import DriveSession
from lucy_teleop_gamepad.gamepad_mapping import drive_controls
from lucy_teleop_gamepad.gamepad_mapping import DriveCommand
from lucy_teleop_gamepad.gamepad_mapping import DriveLimits
from lucy_teleop_gamepad.gamepad_mapping import speed_scale_valid
from lucy_teleop_gamepad.joy_sources import active_source
from lucy_teleop_gamepad.joy_sources import CAR
from lucy_teleop_gamepad.joy_sources import JoySample
from lucy_teleop_gamepad.joy_sources import lock_open
from lucy_teleop_gamepad.joy_sources import PANEL
from lucy_teleop_gamepad.joy_sources import PanelDelay
from lucy_teleop_gamepad.robot_controls import robot_controls
from lucy_teleop_gamepad.robot_controls import RobotControls
from lucy_teleop_gamepad.settings_node import GamepadSettings
from lucy_teleop_gamepad.settings_node import LATCHED
import rclpy
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import Joy
from std_msgs.msg import Bool
from std_msgs.msg import String
from std_srvs.srv import SetBool

JOY_TOPIC = "/joy"
# The control panel's gamepad, drive pad and keyboard, in game_controller_node order.
PANEL_JOY_TOPIC = "/lucy/teleop_gamepad/panel_joy"
# Refreshes the 0.1 s mux lock between panel messages that arrive late over Wi-Fi.
TICK_PERIOD = 0.02
DRIVE_TOPIC = "/drive"
ACTIVE_CLIENT_TOPIC = "/lucy/active_client"
# The mux lock: false unlocks every drive input for 0.1 s, so it follows the deadman binding.
DRIVE_ENABLE_TOPIC = "/drive_enable"
NAVIGATION_ENABLE_SERVICE = "/lucy/navigation/enable"
NAVIGATION_STATUS_TOPIC = "/lucy/navigation/status"
RUNTIME_LOCKED = {field.name for field in fields(DriveLimits)} - {"speed_scale"}


class DriveTeleop(GamepadSettings):
    def __init__(self, robot: str, described: RobotControls) -> None:
        super().__init__(robot, described)
        limits = DriveLimits(**described.drive)
        limits = DriveLimits(
            **{
                field.name: self.declare_parameter(
                    field.name, getattr(limits, field.name)
                ).value
                for field in fields(DriveLimits)
            }
        )
        self._session = DriveSession(drive_controls(self._controls), limits)
        self._navigation_enabled = False
        self._active_client: str | None = None
        self._samples: dict[str, JoySample] = {}
        self._source: str | None = None
        self._panel_delay = PanelDelay()
        self._drive = self.create_publisher(AckermannDriveStamped, DRIVE_TOPIC, 1)
        self._drive_enable = self.create_publisher(Bool, DRIVE_ENABLE_TOPIC, 1)
        self._navigation = self.create_client(SetBool, NAVIGATION_ENABLE_SERVICE)
        self.create_subscription(Joy, JOY_TOPIC, lambda joy: self._on_joy(CAR, joy), 1)
        self.create_subscription(Joy, PANEL_JOY_TOPIC, self._on_panel_joy, 1)
        self.create_timer(TICK_PERIOD, self._on_tick)
        self.create_subscription(
            String, ACTIVE_CLIENT_TOPIC, self._on_active_client, LATCHED
        )
        self.create_subscription(
            String, NAVIGATION_STATUS_TOPIC, self._on_navigation_status, LATCHED
        )

    def _status_fields(self) -> dict:
        session = self._session
        return {
            **super()._status_fields(),
            "enabled": session.enabled,
            "max_speed": session.limits.max_speed,
            "max_reverse": session.limits.max_reverse,
            "boost_speed": session.limits.boost_speed,
            "max_steering": session.limits.max_steering,
            "speed_scale": session.limits.speed_scale,
            "deadman": session.deadman,
            "boosting": session.boosting,
            "source": self._source,
        }

    def _apply(self, parameters) -> str:
        values = {parameter.name: parameter.value for parameter in parameters}
        locked = RUNTIME_LOCKED & set(values)
        if locked:
            return f"{min(locked)} is set at startup only"
        scale = float(values.get("speed_scale", self._session.limits.speed_scale))
        if not speed_scale_valid(scale):
            return "speed_scale must be between 0 and 1"
        reason = super()._apply(parameters)
        if reason:
            return reason
        if "controller" in values or "controls" in values:
            self._send(self._session.set_controls(drive_controls(self._controls)))
        self._session.limits = replace(self._session.limits, speed_scale=scale)
        return ""

    def _disable(self) -> None:
        self._send(self._session.disable())
        self._publish_status()

    def _on_active_client(self, message: String) -> None:
        previous, self._active_client = self._active_client, message.data
        if previous != message.data:
            self._panel_delay = PanelDelay()  # another page, another clock
        if self._session.enabled and should_disable(previous, message.data):
            self._disable()
        if message.data and not self._session.enabled:
            self._session.arm()
            self._publish_status()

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

    def _on_panel_joy(self, joy: Joy) -> None:
        sent = joy.header.stamp.sec + joy.header.stamp.nanosec / 1e9
        deadman = self._session.controls.deadman
        if self._panel_delay.late(time.monotonic(), sent) and deadman < len(
            joy.buttons
        ):
            joy.buttons[deadman] = 0  # still read, so a late Stop press works
        self._on_joy(PANEL, joy)

    def _on_joy(self, source: str, joy: Joy) -> None:
        now = time.monotonic()
        deadman = held(joy.buttons, self._session.controls.deadman)
        self._samples[source] = JoySample(now, deadman)
        active = active_source(now, self._samples)
        outcome = self._session.on_joy(
            joy.buttons, joy.axes, self._navigation_enabled, source, source == active
        )
        if outcome.unlock:
            self._drive_enable.publish(Bool(data=False))
        self._send(outcome.drive)
        if outcome.status_changed or active != self._source:
            self._source = active
            self._publish_status()
        request = outcome.navigation_request
        if request is not None and self._navigation.service_is_ready():
            self._navigation.call_async(SetBool.Request(data=request))

    def _on_tick(self) -> None:
        now = time.monotonic()
        if lock_open(now, self._samples):
            self._drive_enable.publish(Bool(data=False))
        active = active_source(now, self._samples)
        deadman = self._session.deadman
        self._send(self._session.tick(active))
        if active != self._source or deadman != self._session.deadman:
            self._source = active
            self._publish_status()


def main() -> None:
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    robot = os.environ.get("LUCY_ROBOT_PACKAGE", "")
    described = robot_controls(robot)
    teleop = GamepadSettings if described.drive is None else DriveTeleop
    node = teleop(robot, described)
    node.start()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
