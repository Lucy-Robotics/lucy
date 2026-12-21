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

EMPTY_CELL_VOLTS = 3.3
FULL_CELL_VOLTS = 4.2


def steering_from_servo(
    servo: float, gain: float, offset: float, limit: float
) -> float:
    return max(-limit, min(limit, (servo - offset) / gain))


def roll_wheel(angle: float, speed: float, dt: float, radius: float) -> float:
    return math.remainder(angle + speed * dt / radius, math.tau)


def battery_fraction(volts: float, cells: int) -> float:
    charge = (volts / cells - EMPTY_CELL_VOLTS) / (FULL_CELL_VOLTS - EMPTY_CELL_VOLTS)
    return max(0.0, min(1.0, charge))
