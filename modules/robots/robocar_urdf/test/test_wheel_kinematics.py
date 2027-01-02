# Copyright 2026-2027 Lucy Robotics Team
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
from wheel_kinematics import advance
from wheel_kinematics import Pose
from wheel_kinematics import roll_wheel

WHEELBASE = 0.325


def test_a_stopped_car_keeps_its_wheels_still():
    assert roll_wheel(1.0, 0.0, 0.1, 0.05) == 1.0


def test_wheels_turn_by_distance_over_radius():
    assert roll_wheel(0.0, 0.5, 0.1, 0.05) == pytest.approx(1.0)


def test_wheel_angle_wraps_around_a_turn():
    assert abs(roll_wheel(3.0, 1.0, 1.0, 0.5)) <= math.pi


def test_straight_wheels_drive_along_the_heading():
    pose = advance(Pose(0.0, 0.0, math.pi / 2), 1.0, 0.0, 0.5, WHEELBASE)
    assert pose == pytest.approx(Pose(0.0, 0.5, math.pi / 2))


def test_left_steering_turns_the_car_left_and_reverse_turns_it_back():
    left = advance(Pose(0.0, 0.0, 0.0), 1.0, 0.3, 0.1, WHEELBASE)
    assert left.yaw == pytest.approx(0.1 * math.tan(0.3) / WHEELBASE)
    assert advance(left, -1.0, 0.3, 0.1, WHEELBASE).yaw == pytest.approx(0.0)


def test_a_stopped_car_does_not_turn_on_the_spot():
    assert advance(Pose(1.0, 2.0, 0.5), 0.0, 0.34, 1.0, WHEELBASE) == Pose(
        1.0, 2.0, 0.5
    )
