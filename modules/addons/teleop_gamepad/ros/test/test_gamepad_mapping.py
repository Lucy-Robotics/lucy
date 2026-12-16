# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_teleop_gamepad.gamepad_mapping import command_from_axes
from lucy_teleop_gamepad.gamepad_mapping import deadman_held
from lucy_teleop_gamepad.gamepad_mapping import DriveLimits
from lucy_teleop_gamepad.gamepad_mapping import speed_scale_valid
from lucy_teleop_gamepad.gamepad_mapping import STOP
import pytest

LIMITS = DriveLimits()


def _axes(speed: float = 0.0, steering: float = 0.0) -> list[float]:
    return [0.0, speed, 1.0, steering, 0.0, 1.0]


def test_sticks_at_rest_give_a_stopped_car():
    assert command_from_axes(_axes(), LIMITS) == STOP


def test_stick_noise_inside_the_deadzone_is_ignored():
    assert command_from_axes(_axes(0.03, -0.04), LIMITS) == STOP


def test_full_forward_and_full_left_reach_the_limits():
    command = command_from_axes(_axes(1.0, 1.0), LIMITS)
    assert command.speed == pytest.approx(1.0)
    assert command.steering_angle == pytest.approx(0.34)


def test_stick_down_drives_backward():
    assert command_from_axes(_axes(-0.5), LIMITS).speed == pytest.approx(-0.5)


def test_out_of_range_axis_values_never_exceed_the_limits():
    command = command_from_axes(_axes(3.0, -7.0), LIMITS)
    assert command.speed == pytest.approx(1.0)
    assert command.steering_angle == pytest.approx(-0.34)


def test_triggers_resting_at_one_do_not_move_the_car():
    assert command_from_axes([0.0, 0.0, 1.0, 0.0, 0.0, 1.0], LIMITS) == STOP


def test_missing_axes_give_a_stopped_car():
    assert command_from_axes([], LIMITS) == STOP


def test_the_deadman_is_held_only_while_rb_is_pressed():
    limits = DriveLimits()
    assert deadman_held([0, 0, 0, 0, 0, 1], limits)
    assert not deadman_held([0, 0, 0, 0, 1, 0], limits)


def test_a_gamepad_without_the_deadman_button_never_drives():
    assert not deadman_held([1, 1, 1], DriveLimits())


def test_speed_scale_scales_the_speed_but_not_the_steering():
    command = command_from_axes(_axes(1.0, 1.0), DriveLimits(speed_scale=0.25))
    assert command.speed == pytest.approx(0.25)
    assert command.steering_angle == pytest.approx(0.34)


def test_a_speed_scale_outside_zero_to_one_is_clamped():
    assert command_from_axes(_axes(1.0), DriveLimits(speed_scale=4.0)).speed == (
        pytest.approx(1.0)
    )
    assert command_from_axes(_axes(1.0), DriveLimits(speed_scale=-1.0)) == STOP


def test_only_a_speed_scale_from_zero_to_one_is_accepted():
    assert speed_scale_valid(0.0) and speed_scale_valid(1.0)
    assert not speed_scale_valid(-0.1) and not speed_scale_valid(1.1)
