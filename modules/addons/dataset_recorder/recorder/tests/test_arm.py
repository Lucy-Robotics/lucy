# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from conftest import JOINTS
from conftest import RANGES
from dataset_recorder.arm import active_arm
from dataset_recorder.arm import MOTORS
from dataset_recorder.errors import RecorderError
from lerobot.motors import Motor
from lerobot.motors import MotorCalibration
from lerobot.motors import MotorNormMode
from lerobot.motors import SerialMotorsBus
from lucy_calibration.rules.ticks import ticks_to_radians
import pytest

ROBOT = "so_arm101_urdf"
CENTRE = 2048


class LeRobotBus(SerialMotorsBus):
    """LeRobot's own unit conversion, without a serial port."""

    def __init__(self, drive_mode=0):
        self.motors = {
            motor: Motor(
                i,
                "sts3215",
                (
                    MotorNormMode.RANGE_0_100
                    if motor == "gripper"
                    else MotorNormMode.DEGREES
                ),
            )
            for i, motor in enumerate(RANGES, start=1)
        }
        self.calibration = {
            motor: MotorCalibration(i, drive_mode, 0, low, high)
            for i, (motor, (low, high)) in enumerate(RANGES.items(), start=1)
        }

    def _id_to_name(self, motor_id):
        return list(RANGES)[motor_id - 1]

    def _id_to_model(self, motor_id):
        return "sts3215"

    def resolution(self, model):
        return 4096

    def _inverts_in_software(self, motor):
        return True


def lerobot_values(ticks, drive_mode=0):
    values = LeRobotBus(drive_mode)._normalize(dict.fromkeys(range(1, 7), ticks))
    return list(values.values())


def lucy_positions(ticks):
    """The joint positions lucy_ros2_control gives for servos at these ticks."""
    return dict.fromkeys(JOINTS, ticks_to_radians(ticks) - ticks_to_radians(CENTRE))


@pytest.mark.parametrize("ticks", [0, 900, 1982, CENTRE, 2500, 3482, 4095])
def test_a_servo_reads_the_same_as_in_lerobot(config_dir, ticks):
    values = active_arm(ROBOT).to_lerobot(lucy_positions(ticks))
    assert values == pytest.approx(lerobot_values(ticks), abs=1e-3)


def test_an_inverted_gripper_reads_the_same_as_in_lerobot(config_dir):
    preset = config_dir / "configs" / "my_arm.lerobot.json"
    preset.write_text(preset.read_text().replace('"drive_mode": 0', '"drive_mode": 1'))
    values = active_arm(ROBOT).to_lerobot(lucy_positions(2500))
    assert values == pytest.approx(lerobot_values(2500, drive_mode=1), abs=1e-3)


def test_lucys_zero_is_not_lerobots_zero(config_dir):
    at_lucys_zero = dict(
        zip(MOTORS, active_arm(ROBOT).to_lerobot(dict.fromkeys(JOINTS, 0.0)))
    )
    assert at_lucys_zero["elbow_flex"] == pytest.approx(10.95, abs=0.01)


def test_an_arm_without_calibration_is_refused(config_dir):
    (config_dir / "configs" / "my_arm.lerobot.json").unlink()
    with pytest.raises(RecorderError, match="calibrate the arm"):
        active_arm(ROBOT)


def test_a_robot_lerobot_does_not_know_is_refused(config_dir):
    with pytest.raises(RecorderError, match="not an arm LeRobot knows"):
        active_arm("inmoov_urdf")
