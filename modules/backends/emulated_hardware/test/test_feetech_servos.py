# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_emulated_hardware.feetech_servos import FeetechServos
import numpy as np
import pytest

READ_POSITION_OF_1_AND_2 = bytes.fromhex("ff ff fe 06 82 38 04 01 02 3a")
POSITION_2048_OF_1 = bytes.fromhex("ff ff 01 06 00 00 08 00 00 f0")
POSITION_2048_OF_2 = bytes.fromhex("ff ff 02 06 00 00 08 00 00 ef")
BOTH_POSITIONS = POSITION_2048_OF_1 + POSITION_2048_OF_2
HOMING_OFFSET = 31
LOCK = 55


def sync_write(register: int, value: int) -> bytes:
    body = bytes([0xFE, 6, 0x83, register, 1, 1, value])
    return b"\xff\xff" + body + bytes([~sum(body) & 0xFF])


@pytest.fixture
def servos():
    servos = FeetechServos(2)
    servos.set_words(56, np.array([2048, 2048]))
    return servos


def test_each_servo_answers_a_sync_read_in_turn(servos):
    assert servos.answer(READ_POSITION_OF_1_AND_2) == BOTH_POSITIONS


def test_a_frame_that_comes_in_two_parts_is_answered_once_whole(servos):
    assert servos.answer(READ_POSITION_OF_1_AND_2[:5]) == b""
    assert servos.answer(READ_POSITION_OF_1_AND_2[5:]) == BOTH_POSITIONS


def test_a_corrupted_frame_is_ignored_and_the_next_one_answered(servos):
    corrupted = READ_POSITION_OF_1_AND_2[:-1] + b"\x00"
    assert servos.answer(corrupted + READ_POSITION_OF_1_AND_2) == BOTH_POSITIONS


def test_the_calibration_of_a_servo_changes_only_once_unlocked(servos):
    servos.answer(sync_write(HOMING_OFFSET, 7))
    assert servos.memory[0, HOMING_OFFSET] == 0
    servos.answer(sync_write(LOCK, 0) + sync_write(HOMING_OFFSET, 7))
    assert servos.memory[:, HOMING_OFFSET].tolist() == [7, 0]
