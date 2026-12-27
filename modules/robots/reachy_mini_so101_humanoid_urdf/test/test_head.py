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

from __future__ import annotations

import math

from test_default_pose import _position, expanded_mock_robot

PLATFORM_HEAD = (0.0206, -0.0218, 0.629)


def test_the_head_rests_on_its_platform_and_turns_on_three_joints(generated):
    robot = expanded_mock_robot(generated)
    rest = _position(robot, "xl_330", {})
    assert math.dist(rest, PLATFORM_HEAD) < 1e-3, rest
    for joint in ("head_yaw", "head_pitch", "head_roll"):
        turned = _position(robot, "xl_330", {joint: 0.4})
        assert math.dist(turned, rest) > 0.005, f"{joint} does not move the head"
