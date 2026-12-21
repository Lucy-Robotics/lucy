# Copyright 2026 Lucy Robotics Team
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

import math

import pytest
from wheel_kinematics import battery_fraction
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


def test_the_battery_charge_is_linear_from_3_3_to_4_2_volts_a_cell_and_clamped():
    assert battery_fraction(15.0, 4) == pytest.approx(0.5)
    assert battery_fraction(10.0, 4) == 0.0
    assert battery_fraction(17.5, 4) == 1.0
