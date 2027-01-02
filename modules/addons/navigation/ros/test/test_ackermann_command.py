# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import math

from lucy_navigation.ackermann_command import AckermannLimits
from lucy_navigation.ackermann_command import command_from_twist
from lucy_teleop_gamepad.gamepad_mapping import STOP
import pytest

LIMITS = AckermannLimits()


def test_straight_ahead_keeps_the_wheels_centered():
    command = command_from_twist(0.5, 0.0, LIMITS)
    assert command.speed == 0.5
    assert command.steering_angle == 0.0


def test_turning_left_steers_to_the_bicycle_model_angle():
    command = command_from_twist(0.5, 0.5, LIMITS)
    assert command.steering_angle == pytest.approx(math.atan(LIMITS.wheelbase))


def test_turning_right_steers_the_other_way():
    command = command_from_twist(0.5, -0.5, LIMITS)
    assert command.steering_angle == pytest.approx(-math.atan(LIMITS.wheelbase))


def test_reversing_while_turning_left_steers_right():
    command = command_from_twist(-0.5, 0.5, LIMITS)
    assert command.speed == -0.5
    assert command.steering_angle < 0.0


def test_a_tight_turn_is_clamped_to_the_steering_limit():
    assert command_from_twist(0.5, 10.0, LIMITS).steering_angle == LIMITS.max_steering
    assert command_from_twist(0.5, -10.0, LIMITS).steering_angle == -LIMITS.max_steering


def test_speed_is_clamped_to_the_maximum_both_ways():
    assert command_from_twist(3.0, 0.0, LIMITS).speed == LIMITS.max_speed
    assert command_from_twist(-3.0, 0.0, LIMITS).speed == -LIMITS.max_speed


def test_a_slow_command_is_raised_to_the_minimum_speed_keeping_its_sign():
    assert command_from_twist(0.08, 0.0, LIMITS).speed == LIMITS.min_speed
    assert command_from_twist(-0.08, 0.0, LIMITS).speed == -LIMITS.min_speed


def test_a_slow_command_keeps_the_curvature_it_asked_for():
    command = command_from_twist(0.1, 0.1, LIMITS)
    assert command.steering_angle == pytest.approx(math.atan(LIMITS.wheelbase))


def test_turning_in_place_stops_the_car():
    assert command_from_twist(0.0, 1.0, LIMITS) == STOP


def test_a_creeping_command_near_the_goal_stops_instead_of_jumping_to_the_minimum():
    assert command_from_twist(0.01, 0.2, LIMITS) == STOP
    assert command_from_twist(-0.049, 0.0, LIMITS) == STOP
