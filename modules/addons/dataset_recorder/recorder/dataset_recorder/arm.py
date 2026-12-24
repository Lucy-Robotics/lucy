# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""The arm in LeRobot's names and units, from the calibration Lucy has activated."""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path

from dataset_recorder.errors import RecorderError
from lucy_calibration.rules.errors import CalibrationError
from lucy_calibration.rules.ticks import TICKS_PER_TURN
from lucy_calibration.rules.validation import load_calibration
from lucy_config_generator.data_dir import resolve_config_dir
from lucy_config_store.store import ConfigStore
import yaml

ROBOTS = Path(__file__).resolve().parents[4] / "robots"

# LeRobot's SOFollower: its name, and its motors in the order of its features.
ROBOT_TYPE = "so_follower"
GRIPPER = "gripper"
MOTORS = (
    "shoulder_pan",
    "shoulder_lift",
    "elbow_flex",
    "wrist_flex",
    "wrist_roll",
    GRIPPER,
)


@dataclass(frozen=True)
class Servo:
    """One joint: Lucy's mapping to servo angles, and its calibrated range in ticks."""

    joint: str
    offset: float
    direction: float
    scale: float
    range_min: int
    range_max: int
    inverted: bool

    def ticks(self, position: float) -> float:
        """Undo the mapping lucy_ros2_control applies to what the servo measures."""
        servo_rad = position / (self.direction * self.scale) + self.offset
        return servo_rad * TICKS_PER_TURN / math.tau

    def degrees(self, position: float) -> float:
        """LeRobot's degrees: zero at the middle of the range, not at Lucy's zero."""
        middle = (self.range_min + self.range_max) / 2
        return (self.ticks(position) - middle) * 360 / (TICKS_PER_TURN - 1)

    def percent(self, position: float) -> float:
        """LeRobot's gripper opening: 0 to 100 over the range."""
        bounded = min(max(self.ticks(position), self.range_min), self.range_max)
        share = (bounded - self.range_min) / (self.range_max - self.range_min) * 100
        return 100 - share if self.inverted else share


@dataclass(frozen=True)
class Arm:
    command_topic: str
    servos: dict[str, Servo]

    def to_lerobot(self, positions: dict[str, float]) -> list[float]:
        """Joint positions in radians, as LeRobot's values in the order of MOTORS."""
        return [
            (servo.percent if motor == GRIPPER else servo.degrees)(
                positions[servo.joint]
            )
            for motor, servo in self.servos.items()
        ]


def active_arm(robot_package: str) -> Arm:
    store = ConfigStore(
        resolve_config_dir(robot_package),
        defaults_dir=ROBOTS / robot_package / "config" / "hardware",
    )
    if not store.calibration_profile_yaml.is_file():
        raise RecorderError(f"{robot_package} is not an arm LeRobot knows")
    profile = yaml.safe_load(store.calibration_profile_yaml.read_text("utf-8"))
    ranges_json = store.lerobot_json_path(store.get_active_name())
    if not ranges_json.is_file():
        raise RecorderError(
            "the active configuration has no calibration, which LeRobot's units need: "
            "calibrate the arm in the control panel's Calibrate tab"
        )
    active = yaml.safe_load(store.read_active_yaml())
    try:
        servos = _servos(profile, active, load_calibration(ranges_json))
    except (CalibrationError, KeyError) as error:
        raise RecorderError(f"{ranges_json} cannot be used: {error}") from error
    return Arm(profile["controller_topic"], servos)


def _servos(profile: dict, active: dict, ranges: dict) -> dict[str, Servo]:
    joints = {joint["motor"]: joint["name"] for joint in profile["joints"]}
    actuators = {actuator["urdf_joint"]: actuator for actuator in active["actuators"]}
    servos = {}
    for motor in MOTORS:
        actuator = actuators[joints[motor]]
        servos[motor] = Servo(
            joint=joints[motor],
            offset=float(actuator["offset"]),
            direction=float(actuator["direction"]),
            scale=float(actuator["scale"]),
            range_min=ranges[motor]["range_min"],
            range_max=ranges[motor]["range_max"],
            inverted=bool(ranges[motor].get("drive_mode")),
        )
    return servos
