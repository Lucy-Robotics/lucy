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
from typing import NamedTuple


class Pose(NamedTuple):
    x: float
    y: float
    yaw: float


def roll_wheel(angle: float, speed: float, dt: float, radius: float) -> float:
    return math.remainder(angle + speed * dt / radius, math.tau)


def advance(
    pose: Pose, speed: float, steering: float, dt: float, wheelbase: float
) -> Pose:
    yaw_rate = speed * math.tan(steering) / wheelbase
    return Pose(
        pose.x + speed * math.cos(pose.yaw) * dt,
        pose.y + speed * math.sin(pose.yaw) * dt,
        math.remainder(pose.yaw + yaw_rate * dt, math.tau),
    )
