# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_emulated_hardware.feetech_servos import FeetechServos
from lucy_emulated_hardware.servo_memory import ServoMemory
import numpy as np
import pytest

HOMING_OFFSET = 31
GOAL_POSITION = 42


@pytest.fixture
def file(tmp_path):
    return tmp_path / "servo_memory"


def write_homing(file, *offsets: int) -> None:
    servos = FeetechServos(len(offsets))
    memory = ServoMemory(file, servos)
    servos.set_words(HOMING_OFFSET, np.array(offsets))
    servos.set_words(GOAL_POSITION, np.array(offsets))
    memory.save()


def test_an_arm_plugged_in_again_keeps_its_calibration_not_its_goal(file):
    write_homing(file, 100, 700)
    servos = FeetechServos(2)
    ServoMemory(file, servos)
    assert servos.words(HOMING_OFFSET).tolist() == [100, 700]
    assert servos.words(GOAL_POSITION).tolist() == [0, 0]


def test_the_memory_of_an_arm_with_other_servos_is_left_out(file):
    write_homing(file, 100, 700)
    servos = FeetechServos(3)
    ServoMemory(file, servos)
    assert servos.words(HOMING_OFFSET).tolist() == [0, 0, 0]


def test_nothing_is_written_while_the_calibration_does_not_change(file):
    ServoMemory(file, FeetechServos(2)).save()
    assert not file.exists()
