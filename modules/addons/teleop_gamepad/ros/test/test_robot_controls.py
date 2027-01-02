# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from car import CAR
from car import GAMEPAD_DEFAULTS
from car import GENERIC_DEFAULTS
from car import ROBOTS
from lucy_teleop_gamepad.gamepad_mapping import AxisBinding
from lucy_teleop_gamepad.gamepad_mapping import Controls
from lucy_teleop_gamepad.gamepad_mapping import DriveLimits
from lucy_teleop_gamepad.robot_controls import read_robot_controls
import pytest
import yaml


def test_the_car_keeps_the_bindings_and_limits_the_addon_had():
    assert GAMEPAD_DEFAULTS == Controls(
        deadman=9,
        throttle=AxisBinding(axis=5, deadzone=0.08),
        reverse=AxisBinding(axis=4, deadzone=0.08),
        steering=AxisBinding(axis=0, deadzone=0.08),
        boost=1,
        speed_up=3,
        speed_down=2,
        stop=0,
    )
    assert GENERIC_DEFAULTS == Controls(
        deadman=5,
        throttle=AxisBinding(axis=1),
        steering=AxisBinding(axis=3),
        speed_up=3,
        speed_down=2,
        stop=1,
    )
    assert DriveLimits(**CAR.drive) == DriveLimits(4.0, 0.8, 4.0, 0.34)


each_description = pytest.mark.parametrize(
    "path",
    sorted(ROBOTS.glob("*/config/gamepad.yaml")),
    ids=lambda path: path.parts[-3],
)


@each_description
def test_every_robot_description_is_valid_and_starts_with_a_deadman(path):
    described = read_robot_controls(path)
    assert described.actions[0]["action"] == "deadman"
    assert all(
        controls["deadman"] is not None for controls in described.defaults.values()
    )


@each_description
def test_every_described_joint_is_a_motor_of_the_robot(path):
    definition = yaml.safe_load((path.parent / "robot_definition.yaml").read_text())
    motors = {actuator["urdf_joint"] for actuator in definition["actuators"]}
    actions = read_robot_controls(path).actions
    assert {action["joint"] for action in actions if "joint" in action} <= motors


def test_a_robot_without_a_description_has_no_controls(tmp_path):
    described = read_robot_controls(tmp_path / "gamepad.yaml")
    assert described.actions == []
    assert described.drive is None


@pytest.mark.parametrize(
    ("action", "message"),
    [
        ("{action: jump, input: button, hint: Up.}", "has no label"),
        ("{action: jump, input: pedal, label: J, hint: U}", "must be button or axis"),
        (
            "{action: up, input: axis, label: U, hint: U, joint: Elbow}",
            "must be a number",
        ),
        (
            "{action: up, input: axis, label: U, hint: U, joint: Elbow, degrees_per_s: .nan}",
            "must be a number",
        ),
        (
            "{action: up, input: axis, label: U, hint: U, joint: Elbow}",
            "must be a number",
        ),
        (
            "{action: up, input: axis, label: U, hint: U, released_at: open}",
            "must be min or max",
        ),
        (
            "{action: up, input: axis, label: U, hint: U, along: up, mm_per_s: 1}",
            "must be x, y or z",
        ),
        (
            "{action: up, input: axis, label: U, hint: U, along: z}",
            "must be a number",
        ),
        (
            "{action: up, input: axis, label: U, hint: U, along: z, mm_per_s: 1}",
            "along needs lowest_mm",
        ),
    ],
)
def test_a_malformed_action_is_refused(tmp_path, action, message):
    path = tmp_path / "gamepad.yaml"
    path.write_text(f"actions:\n  - {action}\ndefaults: {{}}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        read_robot_controls(path)


def test_the_speed_scale_is_a_float_and_never_read_from_drive(tmp_path):
    path = tmp_path / "gamepad.yaml"
    empty = "actions: []\ndefaults: {}\n"
    path.write_text(f"{empty}speed_scale: 1\n", encoding="utf-8")
    assert isinstance(read_robot_controls(path).speed_scale, float)
    path.write_text(f"{empty}drive: {{speed_scale: 0.5}}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="speed_scale goes beside drive"):
        read_robot_controls(path)
