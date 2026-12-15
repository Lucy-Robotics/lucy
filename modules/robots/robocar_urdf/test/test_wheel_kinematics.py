# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import math

import pytest
from wheel_kinematics import roll_wheel
from wheel_kinematics import steering_from_servo

GAIN, OFFSET, LIMIT = -0.88, 0.5, 0.34


def test_centred_servo_gives_straight_wheels():
    assert steering_from_servo(OFFSET, GAIN, OFFSET, LIMIT) == 0.0


def test_servo_inverts_the_vesc_steering_mapping():
    angle = 0.2
    assert steering_from_servo(
        GAIN * angle + OFFSET, GAIN, OFFSET, LIMIT
    ) == pytest.approx(angle)


def test_steering_stays_within_the_urdf_limit():
    assert steering_from_servo(0.0, GAIN, OFFSET, LIMIT) == LIMIT
    assert steering_from_servo(1.0, GAIN, OFFSET, LIMIT) == -LIMIT


def test_a_stopped_car_keeps_its_wheels_still():
    assert roll_wheel(1.0, 0.0, 0.1, 0.05) == 1.0


def test_wheels_turn_by_distance_over_radius():
    assert roll_wheel(0.0, 0.5, 0.1, 0.05) == pytest.approx(1.0)


def test_wheel_angle_wraps_around_a_turn():
    assert abs(roll_wheel(3.0, 1.0, 1.0, 0.5)) <= math.pi
