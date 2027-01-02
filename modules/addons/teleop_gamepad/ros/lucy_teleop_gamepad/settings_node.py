# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import json

from lucy_teleop_gamepad.controls import load_settings
from lucy_teleop_gamepad.controls import parse_controls
from lucy_teleop_gamepad.controls import save_settings
from lucy_teleop_gamepad.controls import settings_files
from lucy_teleop_gamepad.gamepad_mapping import speed_scale_valid
from lucy_teleop_gamepad.robot_controls import RobotControls
from rcl_interfaces.msg import SetParametersResult
from rclpy.node import Node
from rclpy.qos import QoSDurabilityPolicy
from rclpy.qos import QoSProfile
from std_msgs.msg import String

STATUS_TOPIC = "/lucy/teleop_gamepad/status"
DEFAULT_CONTROLLER = "xbox"
SPEED_SCALE_REFUSED = "speed_scale must be between 0 and 1"

LATCHED = QoSProfile(depth=1, durability=QoSDurabilityPolicy.TRANSIENT_LOCAL)


class GamepadSettings(Node):
    def __init__(self, robot: str, described: RobotControls) -> None:
        super().__init__("lucy_teleop_gamepad")
        self._described = described
        self._controller, self._controls = self._load_settings(robot)
        self.declare_parameter("controller", self._controller)
        self.declare_parameter("controls", json.dumps(self._controls))
        self._speed_scale = self.declare_parameter(
            "speed_scale", described.speed_scale
        ).value
        if not speed_scale_valid(self._speed_scale):
            raise ValueError(SPEED_SCALE_REFUSED)
        self._status = self.create_publisher(String, STATUS_TOPIC, LATCHED)

    def start(self) -> None:
        self.add_on_set_parameters_callback(self._on_set_parameters)
        self._publish_status()

    def _load_settings(self, robot: str) -> tuple[str, dict]:
        actions, defaults = self._described.actions, self._described.defaults
        self._settings_file, shared_before = settings_files(robot)
        is_first = not self._settings_file.is_file()
        path = shared_before if is_first else self._settings_file
        if actions and path.is_file():
            try:
                settings = load_settings(path, actions, defaults)
                if is_first:
                    save_settings(self._settings_file, *settings)
                    path.unlink()
                return settings
            except (OSError, ValueError, KeyError, TypeError) as error:
                self.get_logger().warning(f"{path} ignored: {error}")
        return DEFAULT_CONTROLLER, defaults[DEFAULT_CONTROLLER]

    def _status_fields(self) -> dict:
        return {
            "actions": self._described.actions,
            "controller": self._controller,
            "controls": self._controls,
            "speed_scale": self._speed_scale,
            "lowest_mm": self._described.lowest_mm,
        }

    def _publish_status(self) -> None:
        self._status.publish(String(data=json.dumps(self._status_fields())))

    def _on_set_parameters(self, parameters) -> SetParametersResult:
        reason = self._apply(parameters)
        if reason:
            return SetParametersResult(successful=False, reason=reason)
        self._publish_status()
        return SetParametersResult(successful=True)

    def _apply(self, parameters) -> str:
        values = {parameter.name: parameter.value for parameter in parameters}
        scale = float(values.get("speed_scale", self._speed_scale))
        if not speed_scale_valid(scale):
            return SPEED_SCALE_REFUSED
        if "controller" in values or "controls" in values:
            controller = values.get("controller", self._controller)
            text = values.get("controls", json.dumps(self._controls))
            try:
                controls = parse_controls(
                    text, controller, self._described.actions, self._described.defaults
                )
                save_settings(self._settings_file, controller, controls)
            except (ValueError, OSError) as error:
                return str(error)
            self._controller, self._controls = controller, controls
        self._speed_scale = scale
        return ""
