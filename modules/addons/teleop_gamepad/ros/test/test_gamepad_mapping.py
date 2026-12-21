# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from dataclasses import replace

from lucy_teleop_gamepad.controls import AxisBinding
from lucy_teleop_gamepad.controls import GENERIC_DEFAULTS
from lucy_teleop_gamepad.gamepad_mapping import command_from_axes as _command
from lucy_teleop_gamepad.gamepad_mapping import DriveLimits
from lucy_teleop_gamepad.gamepad_mapping import speed_scale_valid
from lucy_teleop_gamepad.gamepad_mapping import STOP
import pytest

LIMITS = DriveLimits(max_speed=1.0)


def command_from_axes(axes, limits, controls=GENERIC_DEFAULTS):
    return _command(axes, controls, limits)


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
    assert command_from_axes(_axes(-0.5), LIMITS).speed == pytest.approx(-0.4)


def test_out_of_range_axis_values_never_exceed_the_limits():
    command = command_from_axes(_axes(3.0, -7.0), LIMITS)
    assert command.speed == pytest.approx(1.0)
    assert command.steering_angle == pytest.approx(-0.34)


def test_triggers_resting_at_one_do_not_move_the_car():
    assert command_from_axes([0.0, 0.0, 1.0, 0.0, 0.0, 1.0], LIMITS) == STOP


def test_missing_axes_give_a_stopped_car():
    assert command_from_axes([], LIMITS) == STOP


def test_an_inverted_axis_drives_the_other_way():
    controls = replace(GENERIC_DEFAULTS, throttle=AxisBinding(axis=1, invert=True))
    assert command_from_axes(_axes(0.5), LIMITS, controls).speed == pytest.approx(-0.4)


def test_each_axis_has_its_own_deadzone():
    controls = replace(GENERIC_DEFAULTS, steering=AxisBinding(axis=3, deadzone=0.3))
    command = command_from_axes(_axes(0.2, 0.2), LIMITS, controls)
    assert command.speed == pytest.approx(0.2)
    assert command.steering_angle == 0.0


def test_speed_scale_scales_the_speed_but_not_the_steering():
    command = command_from_axes(
        _axes(1.0, 1.0), DriveLimits(max_speed=1.0, speed_scale=0.25)
    )
    assert command.speed == pytest.approx(0.25)
    assert command.steering_angle == pytest.approx(0.34)


def test_the_chosen_top_speed_caps_reverse_without_slowing_it_below():
    backward = _axes(-1.0)
    assert command_from_axes(backward, DriveLimits(speed_scale=0.5)).speed == -0.8
    slow = command_from_axes(backward, DriveLimits(speed_scale=0.1)).speed
    assert slow == pytest.approx(-0.4)


def test_a_speed_scale_outside_zero_to_one_is_clamped():
    assert command_from_axes(
        _axes(1.0), DriveLimits(max_speed=1.0, speed_scale=4.0)
    ).speed == (pytest.approx(1.0))
    assert (
        command_from_axes(_axes(1.0), DriveLimits(max_speed=1.0, speed_scale=-1.0))
        == STOP
    )


def test_only_a_speed_scale_from_zero_to_one_is_accepted():
    assert speed_scale_valid(0.0) and speed_scale_valid(1.0)
    assert not speed_scale_valid(-0.1) and not speed_scale_valid(1.1)
