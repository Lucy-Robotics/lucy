#!/usr/bin/env python3
# Copyright 2025 Lucy Robotics Team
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

from pathlib import Path

from lucy_control_supervisor.robot_launch import control_launch_description

ROBOT = Path(__file__).resolve().parents[1]


def generate_launch_description():
    return control_launch_description(
        ROBOT.name,
        ROBOT,
        # Uncalibrated arm: the calibration wizard reads the servos via the bridge.
        bridge_when_uncalibrated=True,
    )
